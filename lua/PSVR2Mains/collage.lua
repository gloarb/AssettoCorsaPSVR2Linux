-- Gluing ("collage") a hand onto the rim of the game wheel. Pure Lua (tables {x, y, z}), tested outside the game by test_collage.py.
-- A wheel = { centre, axe (axis, towards the driver), midi (from the centre to the top of the rim), rayon (radius of the middle of the rim) }.
local M = {}
M.PRES, M.LOIN = 0.06, 0.12      -- glued when closer to the rim than PRES, free beyond LOIN

local function dot(a, b) return a[1] * b[1] + a[2] * b[2] + a[3] * b[3] end
local function cross(a, b) return { a[2] * b[3] - a[3] * b[2], a[3] * b[1] - a[1] * b[3], a[1] * b[2] - a[2] * b[1] } end

-- components of a vector in the basis (midi, axe^midi, axe) of a wheel, and back
local function versBase(v, q) local c = cross(v.axe, v.midi) return dot(q, v.midi), dot(q, c), dot(q, v.axe) end
local function depuisBase(v, a, b, c)
  local d = cross(v.axe, v.midi)
  return { a * v.midi[1] + b * d[1] + c * v.axe[1], a * v.midi[2] + b * d[2] + c * v.axe[2], a * v.midi[3] + b * d[3] + c * v.axe[3] }
end

function M.poids(distance)
  if distance <= M.PRES then return 1 end
  if distance >= M.LOIN then return 0 end
  local t = (M.LOIN - distance) / (M.LOIN - M.PRES)
  return t * t * (3 - 2 * t)
end

-- points: list of {x, y, z}, the first one is the palm. Returns the glued list and the weight applied.
function M.colle(points, reel, jeu)
  local p = points[1]
  local q = { p[1] - reel.centre[1], p[2] - reel.centre[2], p[3] - reel.centre[3] }
  local a, b, h = versBase(reel, q)
  local rho = math.sqrt(a * a + b * b)
  local dr = rho - reel.rayon
  local w = M.poids(math.sqrt(dr * dr + h * h))
  local out = {}
  if w == 0 or rho < 1e-6 then
    for i = 1, #points do out[i] = { points[i][1], points[i][2], points[i][3] } end
    return out, 0
  end
  -- palm: same angle, same radial and axial offsets, on the game wheel
  local k = (jeu.rayon + dr) / rho
  local pj = depuisBase(jeu, a * k, b * k, h)
  pj[1], pj[2], pj[3] = pj[1] + jeu.centre[1], pj[2] + jeu.centre[2], pj[3] + jeu.centre[3]
  for i = 1, #points do
    local d = { points[i][1] - p[1], points[i][2] - p[2], points[i][3] - p[3] }
    local r = depuisBase(jeu, versBase(reel, d))            -- rigid rotation from the real wheel to the game wheel
    out[i] = { points[i][1] + w * (pj[1] + r[1] - points[i][1]), points[i][2] + w * (pj[2] + r[2] - points[i][2]), points[i][3] + w * (pj[3] + r[3] - points[i][3]) }
  end
  return out, w
end

-- Rotates points around the axis of a wheel (angle in radians, counter-clockwise around the axis).
function M.tourne(points, v, angle)
  local c, s, out = math.cos(angle), math.sin(angle), {}
  for i = 1, #points do
    local q = { points[i][1] - v.centre[1], points[i][2] - v.centre[2], points[i][3] - v.centre[3] }
    local k, x = dot(v.axe, q), cross(v.axe, q)
    out[i] = { v.centre[1] + q[1] * c + x[1] * s + v.axe[1] * k * (1 - c), v.centre[2] + q[2] * c + x[2] * s + v.axe[2] * k * (1 - c),
               v.centre[3] + q[3] * c + x[3] * s + v.axe[3] * k * (1 - c) }
  end
  return out
end

-- Alignment waits until the tracking service has seen the label at its place again (repere_ok = true). If it is never
-- seen (hidden), it does not block forever: after ATTENTE_REPERE_S the saved measurement is used as it is.
M.ATTENTE_REPERE_S = 10
function M.repereVerifie(repereOk, attente)
  if repereOk == true then return true end
  if repereOk == false then return false end
  return attente >= M.ATTENTE_REPERE_S
end

-- Data older than 0.5 s (tracking service stopped) is not drawn.
function M.frais(age) return age ~= nil and age < 0.5 end

-- When in doubt, the hand stays on the wheel: a hand that was holding the rim (last weight > 0.5) is only released if the
-- tracker sees it elsewhere for DOUTE_S in a row. A single or false detection does not unglue it.
M.DOUTE_S = 1.0
-- How long the hand has been seen somewhere other than on the rim. A false detection jumps from place to place: a move
-- of more than SAUT_M between two frames resets the count. Only a hand seen away consistently counts.
M.SAUT_M = 0.05
function M.doute(loin, dt, deplacement)
  if deplacement ~= nil and deplacement > M.SAUT_M then return 0 end
  return loin + dt
end
function M.garde(dernierPoids, poidsVu, dureeVueLoin)
  return dernierPoids ~= nil and dernierPoids > 0.5 and poidsVu <= 0.5 and dureeVueLoin < M.DOUTE_S
end

-- Alignment requires a room -> car transform averaged over many frames; to draw the hands, a few frames are
-- enough. Without this, driving off right after a correction left the hands unglued for the whole race.
M.MINIMUM_DESSIN = 3
function M.dessinable(passagePret, nEch) return passagePret or nEch >= M.MINIMUM_DESSIN end

return M
