-- PSVR2 Mains 1.5
-- 1) Reads the headset pose in the room and the real wheel measurement (/dev/shm/psvr2_piece.json, program volant.publie).
-- 2) Estimates the room -> car transform by comparing the headset as seen by SteamVR and as seen by the game.
-- 3) Moves the view by itself (SteamVR origin) so that the centre of the game wheel lands on that of the real wheel.
-- 4) Draws the hands (/dev/shm/psvr2_mains.json, head frame).
local FICHIER_MAINS = 'Z:\\dev\\shm\\psvr2_mains.json'
local FICHIER_PIECE = 'Z:\\dev\\shm\\psvr2_piece.json'
local collage = require('collage')
-- By default nothing is drawn over the game: neither the hand skeletons nor the markers (the game's own driver hands,
-- animated through the virtual controllers, are enough). Both can be switched back on in the app window.
local reglages = ac.storage({ actif = false, auto = true, reperes = false, coller = true, epaisseur = 0.012, avanceReel = 0.025 }, 'psvr2mains2_')
local TUBE_M = 0.015            -- half thickness of a rim: outer radius -> middle of the rim

local ECHANTILLONS, MINIMUM = 60, 30
local IMMOBILE_M = 0.002        -- maximum head movement between two frames for the sample to count
local SAUT_M, SAUT_S = 0.03, 0.5
local SEUIL_REGLAGE_M = 0.008   -- below this, nothing is moved any more
local LIMITE_M = 2.4            -- maximum move requested in one go, per axis
local ESSAIS_MAX = 6
local VITESSE_MAX_KMH = 2
local SEUIL_LACET, SEUIL_RETOUCHE_LACET, LACET_MAX = 0.009, 0.044, 0.55   -- 0.5°, 2.5°, 31°
local IMMOBILE_RAD = 0.0015     -- maximum head rotation between two frames for the sample to count
local ATTENTE_RETOUCHE_S = 2.0  -- once aligned, the offset must last this long before a touch-up
local TENUE_COLLEE_S, TENUE_LIBRE_S = 3600, 0.5   -- lost hand: on the rim it stays until it is seen again; in the air, a short moment
local SEUIL_RETOUCHE_M = 0.02    -- once aligned, a touch-up only happens if the offset exceeds this value

-- ---------- state ----------
local piece, tPiece, agePiece = nil, -1, 0
local mains, tMains, ageMains = {}, -1, 1e9
local attenteRepere = 0
local ech, nEch, iEch = {}, 0, 0            -- samples of the transform: {a1, a2, a3, t} (vec3)
local A = { vec3(1, 0, 0), vec3(0, 1, 0), vec3(0, 0, 1) }   -- images in the car of the three room axes
local T = vec3()                                            -- image of the room origin
local passagePret = false
local ancienneTete = nil
local dureeSaut = 0
local essais, etat, ecart = 0, 'starting', nil
local attente = 0
local noeudVolant = nil
local numeroDemande = 0
local poidsColle = {}
local lacet, horloge, derniere = nil, 0, {}
local dureeHorsSeuil, ancienRegard, etaitCale = 0, nil, false
local dejaCale = false
local dernierCentre = nil

local function videPassage()
  ech, nEch, iEch, passagePret, dureeSaut = {}, 0, 0, false, 0
end

-- p: table {x, y, z} in the room -> vec3 in the car frame
local function pieceVersVoiture(p, out)
  out = out or vec3()
  return out:set(T):addScaled(A[1], p[1]):addScaled(A[2], p[2]):addScaled(A[3], p[3])
end

local function directionVersVoiture(d, out)
  out = out or vec3()
  return out:set(0, 0, 0):addScaled(A[1], d[1]):addScaled(A[2], d[2]):addScaled(A[3], d[3])
end

local function centreVolantJeu(car)
  if noeudVolant == nil then
    local n = ac.findNodes('carRoot:0'):findNodes('STEER_HR')
    if n:size() == 0 then n = ac.findNodes('carRoot:0'):findNodes('STEER_LR') end
    noeudVolant = n:size() > 0 and n or false
  end
  if not noeudVolant then return nil end
  return car.worldToLocal:transformPoint(noeudVolant:getWorldTransformationRaw().position)
end

-- game wheel in the car frame: centre, axis towards the driver, 12 o clock direction, radius of the middle of the rim
local rayonJeu, avanceJeu, methodeJeu = nil, 0, ''
local function volantJeu(car)
  local origineVolant = centreVolantJeu(car)
  if not origineVolant then return nil end
  if rayonJeu == nil then
    -- Where is the rim relative to the origin of the wheel node? The origin can be 20 cm behind it (single-seaters).
    -- 1) the thumbs of the virtual driver wrap around the rim: they give its plane and its radius, for every car;
    -- 2) failing that, the bounding box of the node (wrong on some cars).
    local Mv = noeudVolant:getWorldTransformationRaw()
    local zs, rs, n = 0, 0, 0
    for _, nom in ipairs({ 'DRIVER:HAND_L_Thumb2', 'DRIVER:HAND_R_Thumb2' }) do
      local ok, nd = pcall(function () return ac.findNodes('carRoot:0'):findNodes(nom) end)
      if ok and nd and nd:size() > 0 then
        local d = nd:getWorldTransformationRaw().position - Mv.position
        local z = d:dot(Mv.look)
        zs = zs + z; rs = rs + (d - Mv.look * z):length(); n = n + 1
      end
    end
    local z, r = n == 2 and zs / 2 + TUBE_M or nil, n == 2 and rs / 2 + TUBE_M or nil
    if z and z > -0.35 and z < 0.05 and r > 0.09 and r < 0.20 then
      rayonJeu, avanceJeu, methodeJeu = r, z, 'thumbs'
    else
      local ok, mini, maxi = pcall(function () return noeudVolant:getLocalAABB() end)
      if ok and mini and maxi and maxi.x - mini.x < 0.45 and mini.z > -0.15 then
        rayonJeu, avanceJeu, methodeJeu = math.max((maxi.x - mini.x) / 2 - TUBE_M, 0.08), math.max(math.min(mini.z + TUBE_M, 0.02), -0.12), 'box'
      else rayonJeu, avanceJeu, methodeJeu = 0.125, 0, 'default' end
    end
  end
  local versAvant = car.worldToLocal:transformVector(noeudVolant:getWorldTransformationRaw().look):normalize()
  local centre = origineVolant:clone():addScaled(versAvant, avanceJeu)
  local axe = versAvant * -1
  local midi = vec3(0, 1, 0):addScaled(axe, -axe.y):normalize()        -- up, within the wheel plane: does not rotate with the wheel
  return { centre = { centre.x, centre.y, centre.z }, axe = { axe.x, axe.y, axe.z }, midi = { midi.x, midi.y, midi.z }, rayon = rayonJeu },
         centre, axe
end

-- real wheel in the car: centre of the rim plane, axis towards the driver
local function volantReel()
  local v = piece.volant
  local a = directionVersVoiture(v.axe)
  local c = pieceVersVoiture(v.centre):addScaled(a, reglages.avanceReel)
  return c, a
end

-- position and yaw offset between the game wheel and the real wheel
local biaisJeu = nil   -- angle (seen from above) between the game steering column and the car axis, in degrees
local function mesureEcart(car)
  local _, cj, aj = volantJeu(car)
  if not cj then return false end
  biaisJeu = math.deg(math.atan2(aj.x, -aj.z))
  local cr = volantReel()
  ecart = cj - cr
  -- yaw: angle, around the room vertical, that brings the game wheel axis onto the real wheel axis
  local r = piece.volant.axe
  local gx, gz = A[1]:dot(aj), A[3]:dot(aj)
  lacet = math.atan2(gz * r[1] - gx * r[3], gx * r[1] + gz * r[3])
  return true
end

local function lis(fichier)
  local txt = io.load(fichier)
  if not txt then return nil end
  local ok, d = pcall(JSON.parse, txt)
  return ok and d or nil
end

-- instantaneous transform: headset in the car (game) against headset in the room (SteamVR)
local a1, a2, a3, tt, sideC = vec3(), vec3(), vec3(), vec3(), vec3()
local function passageInstantane(sim, car, c)
  local posC = car.worldToLocal:transformPoint(sim.headsetPosition)
  local lookC = car.worldToLocal:transformVector(sim.headsetLook):normalize()
  local upC = car.worldToLocal:transformVector(sim.headsetUp):normalize()
  sideC:set(lookC):cross(upC):normalize()
  -- c = 3x4 matrix head -> room, row by row; columns = head axes x (right), y (up), z (back)
  a1:set(0, 0, 0):addScaled(sideC, c[1]):addScaled(upC, c[2]):addScaled(lookC, -c[3])
  a2:set(0, 0, 0):addScaled(sideC, c[5]):addScaled(upC, c[6]):addScaled(lookC, -c[7])
  a3:set(0, 0, 0):addScaled(sideC, c[9]):addScaled(upC, c[10]):addScaled(lookC, -c[11])
  tt:set(posC):addScaled(a1, -c[4]):addScaled(a2, -c[8]):addScaled(a3, -c[12])
end

local function moyennePassage()
  local s1, s2, s3, st = vec3(), vec3(), vec3(), vec3()
  for _, e in ipairs(ech) do s1:add(e[1]); s2:add(e[2]); s3:add(e[3]); st:add(e[4]) end
  -- re-orthonormalisation: a2 (room vertical) first, then a1, then a3
  s2:normalize()
  s1:addScaled(s2, -s1:dot(s2)):normalize()
  local c3 = s1:clone():cross(s2)
  if c3:dot(s3) < 0 then c3:scale(-1) end
  A[1]:set(s1); A[2]:set(s2); A[3]:set(c3:normalize())
  T:set(st):scale(1 / #ech)
end

local tmp, tmp2 = vec3(), vec3()
local function regleSiege(car)
  if not (reglages.auto and passagePret and piece and piece.volant) then return end
  if piece.repere_ok == false then etat = 'the real wheel has moved: measuring it again' return end
  -- nothing is moved before the tracking service has seen the label at its place again (or, if it stays hidden, after a delay)
  if not collage.repereVerifie(piece.repere_ok, attenteRepere) then
    attenteRepere = attenteRepere + ac.getSim().dt; etat = 'checking where the real wheel is' return
  end
  if not mesureEcart(car) then etat = 'game wheel not found' return end
  local bonnePosition = ecart:length() < (dejaCale and SEUIL_RETOUCHE_M or SEUIL_REGLAGE_M)
  local bonLacet = math.abs(lacet) < (dejaCale and SEUIL_RETOUCHE_LACET or SEUIL_LACET)
  if bonnePosition and bonLacet then etat = 'aligned'; dejaCale = true; etaitCale = true; essais = 0; dureeHorsSeuil = 0 return end
  -- already aligned once: wait for the offset to last before touching up (a single measurement can be spoilt by a head movement)
  if etaitCale and dejaCale then
    dureeHorsSeuil = dureeHorsSeuil + ac.getSim().dt
    if dureeHorsSeuil < ATTENTE_RETOUCHE_S then return end
  end
  dejaCale = false; dureeHorsSeuil = 0
  if essais >= ESSAIS_MAX then etat = 'alignment stopped after ' .. ESSAIS_MAX .. ' attempts' return end
  if math.abs(ecart.x) > LIMITE_M or math.abs(ecart.y) > LIMITE_M or math.abs(ecart.z) > LIMITE_M or math.abs(lacet) > LACET_MAX then
    etat = string.format('offset too large (%+.0f / %+.0f / %+.0f cm, %+.0f°): nothing changed', ecart.x * 100, ecart.y * 100, ecart.z * 100, math.deg(lacet))
    return
  end
  -- the game seat is clamped fore and aft: the tracking service is asked to move the SteamVR origin instead
  numeroDemande = numeroDemande + 1
  local v = piece.volant
  local ax = reglages.avanceReel
  io.save('Z:\\dev\\shm\\psvr2_demande.json', string.format('{"n":%d,"piece":[%.4f,%.4f,%.4f],"lacet":%.5f,"pivot":[%.4f,%.4f,%.4f]}',
    os.time() * 100 + numeroDemande % 100, A[1]:dot(ecart), A[2]:dot(ecart), A[3]:dot(ecart), bonLacet and 0 or lacet,
    v.centre[1] + v.axe[1] * ax, v.centre[2] + v.axe[2] * ax, v.centre[3] + v.axe[3] * ax))
  essais = essais + 1
  etat = string.format('view moved by %+.1f / %+.1f / %+.1f cm, turned by %+.1f° (attempt %d)', ecart.x * 100, ecart.y * 100, ecart.z * 100, bonLacet and 0 or math.deg(lacet), essais)
  videPassage(); attente = 0.6
end

-- Driver hands (animated by the game from the virtual controllers): record, at every frame, of the controller as seen
-- by the game, of the driver hand bone and of the tracked joints, in the car frame. Used to tune, outside the game, the
-- offset between the two. Only active while the file /dev/shm/psvr2_releve_pilote exists.
local OS_PILOTE = { 'RIG_HAND_L', 'RIG_HAND_R', 'HAND_Index1', 'HAND_Index4', 'HAND_Middle1', 'HAND_Middle4', 'HAND_Pinkie1', 'HAND_Pinkie4' }
local noeudsPilote, lignesPilote, releveVoulu = nil, {}, false
local function v3(v) return string.format('[%.4f,%.4f,%.4f]', v.x, v.y, v.z) end
local function repere(car, M)   -- position and three axes of a world matrix, in the car frame
  return string.format('[%s,%s,%s,%s]', v3(car.worldToLocal:transformPoint(M.position)), v3(car.worldToLocal:transformVector(M.side)),
    v3(car.worldToLocal:transformVector(M.up)), v3(car.worldToLocal:transformVector(M.look)))
end
local function relevePilote(car)
  if not (releveVoulu and car and passagePret and piece) or #lignesPilote > 400 then return end
  if not noeudsPilote then
    noeudsPilote = {}
    for _, nom in ipairs(OS_PILOTE) do
      local ok, nd = pcall(function () return ac.findNodes('carRoot:0'):findNodes('DRIVER:' .. nom) end)
      if ok and nd and nd:size() > 0 then noeudsPilote[nom] = nd end
    end
  end
  local t = { string.format('"t":%.3f', horloge) }
  for nom, nd in pairs(noeudsPilote) do t[#t + 1] = string.format('"%s":%s', nom, repere(car, nd:getWorldTransformationRaw())) end
  local vr = ac.getVR()
  if vr then
    for h = 0, 1 do
      local m = vr.hands[h]
      t[#t + 1] = string.format('"manette%d":{"active":%s,"brut":%s,"voiture":%s}', h, tostring(m.active),
        string.format('[%s,%s,%s,%s]', v3(m.transform.position), v3(m.transform.side), v3(m.transform.up), v3(m.transform.look)), repere(car, m.transform))
    end
  end
  local v = vec3()
  for _, nom in ipairs({ 'gauche', 'droite' }) do
    local j = piece[nom]
    if j and #j >= 26 then
      local u = {}
      for i = 1, 26 do pieceVersVoiture(j[i], v); u[i] = v3(v) end
      t[#t + 1] = string.format('"%s":[%s]', nom, table.concat(u, ','))
    end
  end
  lignesPilote[#lignesPilote + 1] = '{' .. table.concat(t, ',') .. '}'
end
local function journalPilote()
  releveVoulu = io.fileExists('Z:\\dev\\shm\\psvr2_releve_pilote')
  if #lignesPilote > 0 then io.save('Z:\\dev\\shm\\psvr2_pilote.json', table.concat(lignesPilote, '\n') .. '\n') end
  lignesPilote = {}
end

local depuisJournal, nImages = 0, 0
-- log of hand events (releases, drawing modes), written along with the state: lets you understand afterwards why a hand let go
local evenements, modeDessin = {}, nil
local function note(texte)
  evenements[#evenements + 1] = string.format('%s %s', os.date('%H:%M:%S'), texte)
  if #evenements > 200 then table.remove(evenements, 1) end
end
local function journal(dt)
  -- once per second the state is written so that it can be read outside the game (diagnostics)
  depuisJournal = depuisJournal + dt; nImages = nImages + 1
  if depuisJournal < 1 then return end
  local ips = nImages / depuisJournal
  depuisJournal, nImages = 0, 0
  local s = ac.getOnboardCameraParams(0).position
  if #evenements > 0 then io.save('Z:\\dev\\shm\\psvr2_mains_evenements.txt', table.concat(evenements, '\n') .. '\n') end
  io.save('Z:\\dev\\shm\\psvr2_app.json', string.format(
    '{"ips":%.0f,"etat":"%s","pret":%s,"echantillons":%d,"essais":%d,"ecart_cm":%s,"ecart_piece_cm":%s,"lacet_deg":%s,"colle":[%s,%s],"rayon_jeu":%s,"avance_jeu":%.3f,"methode":"%s","biais_jeu_deg":%s,"siege":[%.4f,%.4f,%.4f],"voiture":"%s"}',
    ips, etat, tostring(passagePret), nEch, essais,
    ecart and string.format('[%.2f,%.2f,%.2f]', ecart.x * 100, ecart.y * 100, ecart.z * 100) or 'null',
    (ecart and passagePret) and string.format('[%.2f,%.2f,%.2f]', A[1]:dot(ecart) * 100, A[2]:dot(ecart) * 100, A[3]:dot(ecart) * 100) or 'null',
    lacet and string.format('%.2f', math.deg(lacet)) or 'null',
    poidsColle.gauche and string.format('%.2f', poidsColle.gauche) or 'null', poidsColle.droite and string.format('%.2f', poidsColle.droite) or 'null',
    rayonJeu and string.format('%.3f', rayonJeu) or 'null', avanceJeu, methodeJeu, biaisJeu and string.format('%.2f', biaisJeu) or 'null', s.x, s.y, s.z, ac.getCarID(0) or ''))
  pcall(journalPilote)
end

local function avance(dt)
  horloge = horloge + dt
  local sim, car = ac.getSim(), ac.getCar(0)
  local m = lis(FICHIER_MAINS)
  if m and m.t ~= tMains then mains, tMains, ageMains = { gauche = m.gauche, droite = m.droite }, m.t, 0 else ageMains = ageMains + dt end
  local p = lis(FICHIER_PIECE)
  if p and p.t ~= tPiece then piece, tPiece, agePiece = p, p.t, 0 else agePiece = agePiece + dt end
  if piece and piece.volant then
    local c = piece.volant.centre
    if dernierCentre and math.abs(c[1] - dernierCentre[1]) + math.abs(c[2] - dernierCentre[2]) + math.abs(c[3] - dernierCentre[3]) > 0.005 then essais = 0 end   -- the wheel was measured again
    dernierCentre = c
  end
  if not piece or agePiece > 0.5 then etat = 'tracking stopped (no headset pose)'; ancienneTete = nil return end
  local c = piece.casque
  if not c or not car then etat = 'headset not tracked'; ancienneTete = nil return end
  if attente > 0 then attente = attente - dt; ancienneTete = nil return end
  -- While driving, the game reports the head one frame behind the car: at 150 km/h that is a 35 cm apparent offset
  -- (measured). The transform is therefore only estimated and checked at standstill; while driving it is kept as is.
  if car.speedKmh > VITESSE_MAX_KMH then ancienneTete = nil; dureeSaut = 0; etat = passagePret and (dejaCale and 'aligned (driving, nothing is touched)' or 'waiting for the car to stop') or string.format('driving: alignment will finish at standstill (%d/%d)', nEch, MINIMUM) return end

  passageInstantane(sim, car, c)
  local immobile = ancienneTete and math.abs(c[4] - ancienneTete[1]) + math.abs(c[8] - ancienneTete[2]) + math.abs(c[12] - ancienneTete[3]) < IMMOBILE_M
  ancienneTete = { c[4], c[8], c[12] }
  -- the head must not rotate either (c[3], c[7], c[11] = its back axis in the room)
  if immobile and ancienRegard and math.abs(c[3] - ancienRegard[1]) + math.abs(c[7] - ancienRegard[2]) + math.abs(c[11] - ancienRegard[3]) > IMMOBILE_RAD then immobile = false end
  ancienRegard = { c[3], c[7], c[11] }

  if passagePret and piece.volant then
    -- jump of the transform (recentre, seat moved by hand): start again from scratch
    local v = piece.volant.centre
    tmp2:set(tt):addScaled(a1, v[1]):addScaled(a2, v[2]):addScaled(a3, v[3])
    if (tmp2 - pieceVersVoiture(v, tmp)):length() > SAUT_M then dureeSaut = dureeSaut + dt else dureeSaut = 0 end
    if dureeSaut > SAUT_S then videPassage(); essais = 0; dejaCale = false; etat = 'recentre detected' end
  end

  if immobile then
    iEch = iEch % ECHANTILLONS + 1
    ech[iEch] = { a1:clone(), a2:clone(), a3:clone(), tt:clone() }
    nEch = math.min(nEch + 1, ECHANTILLONS)
    if nEch >= MINIMUM then moyennePassage(); passagePret = true
    elseif nEch >= collage.MINIMUM_DESSIN then moyennePassage() end   -- already good enough to draw the hands
  end
  if not passagePret then etat = string.format('estimating the room -> car transform (%d/%d)', nEch, MINIMUM) return end
  if piece.volant then mesureEcart(car) end
  if nEch >= ECHANTILLONS then regleSiege(car) end
end

function script.update(dt)
  avance(dt)
  journal(dt)
end

-- ---------- drawing ----------
-- 26 OpenXR joints: 0 palm, 1 wrist, 2-5 thumb, 6-10 index, 11-15 middle, 16-20 ring, 21-25 little finger
local OS = { {1,2},{2,3},{3,4},{4,5}, {1,6},{6,7},{7,8},{8,9},{9,10}, {1,11},{11,12},{12,13},{13,14},{14,15},
             {1,16},{16,17},{17,18},{18,19},{19,20}, {1,21},{21,22},{22,23},{23,24},{24,25}, {6,11},{11,16},{16,21} }
local PEAU, VERT, ROUGE = rgbm(3, 2.4, 1.8, 1), rgbm(0, 4, 0, 1), rgbm(4, 0, 0, 1)
local P = {}
for i = 1, 26 do P[i] = vec3() end
local side, up, look, origine = vec3(), vec3(), vec3(), vec3()
local q1, q2, e1, e2, ax, ce = vec3(), vec3(), vec3(), vec3(), vec3(), vec3()

render.on('main.root.transparent', function ()
  if not reglages.actif then return end
  local sim, car = ac.getSim(), ac.getCar(0)
  pcall(relevePilote, car)
  if reglages.reperes and car and passagePret and piece and piece.volant then
    -- green circle: the real wheel, brought into the car; red cross: centre of the game wheel
    local v = piece.volant
    local cr, ar = volantReel()
    ce:set(cr); ax:set(ar); directionVersVoiture(v.midi, e1)
    e2:set(ax):cross(e1):normalize()
    for i = 0, 23 do
      local u, w = i / 24 * 2 * math.pi, (i + 1) / 24 * 2 * math.pi
      q1:set(ce):addScaled(e1, v.rayon * math.cos(u)):addScaled(e2, v.rayon * math.sin(u))
      q2:set(ce):addScaled(e1, v.rayon * math.cos(w)):addScaled(e2, v.rayon * math.sin(w))
      render.debugLine(car.bodyTransform:transformPoint(q1), car.bodyTransform:transformPoint(q2), VERT, VERT)
    end
    q1:set(ce):addScaled(e1, v.rayon)
    render.debugLine(car.bodyTransform:transformPoint(ce), car.bodyTransform:transformPoint(q1), VERT, VERT)
    local _, jeu = volantJeu(car)
    if jeu then
      for _, d in ipairs({ vec3(0.03, 0, 0), vec3(0, 0.03, 0), vec3(0, 0, 0.03) }) do
        render.debugLine(car.bodyTransform:transformPoint(jeu - d), car.bodyTransform:transformPoint(jeu + d), ROUGE, ROUGE)
      end
    end
  end
  local dansLaPiece = car and collage.dessinable(passagePret, nEch) and piece and collage.frais(agePiece)   -- tracking stopped: nothing is drawn from stale data
  if dansLaPiece then
    -- hands placed relative to the room (they do not slide when the head moves), then glued onto the game rim
    local reel, jeu = nil, nil
    if reglages.coller and piece.volant then
      local c, a = volantReel()
      local m = directionVersVoiture(piece.volant.midi)
      reel = { centre = { c.x, c.y, c.z }, axe = { a.x, a.y, a.z }, midi = { m.x, m.y, m.z }, rayon = piece.volant.rayon - TUBE_M }
      jeu = volantJeu(car)
    end
    poidsColle = {}
    for _, nom in ipairs({ 'gauche', 'droite' }) do
      local j, pts = piece[nom], nil
      if j and #j >= 26 then
        pts = {}
        for i = 1, 26 do pieceVersVoiture(j[i], q1); pts[i] = { q1.x, q1.y, q1.z } end
        local w = 0
        if reel and jeu then pts, w = collage.colle(pts, reel, jeu) end
        local d = derniere[nom]
        if d and jeu and collage.garde(d.w, w, d.loin or 0) then
          -- seen away from the rim for too short a time to be believed: it stays glued and turns with the wheel
          local pm, dep = pts[1], nil
          if d.pLoin then dep = math.sqrt((pm[1] - d.pLoin[1]) ^ 2 + (pm[2] - d.pLoin[2]) ^ 2 + (pm[3] - d.pLoin[3]) ^ 2) end
          d.loin = collage.doute(d.loin or 0, math.max(0, horloge - (d.vu or horloge)), dep); d.vu = horloge; d.pLoin = pm
          pts = collage.tourne(d.pts, jeu, -math.rad(car.steer - d.braquage)); w = d.w
        else
          if d and d.w > 0.5 and w <= 0.5 then note(string.format('%s released: seen away from the rim for %.1f s (weight %.2f)', nom, d.loin or 0, w)) end
          derniere[nom] = { pts = pts, t = horloge, w = w, braquage = car.steer, vu = horloge }
        end
        poidsColle[nom] = w
      else
        -- hand lost by the tracker: the last position is kept for a short moment; if it was holding the wheel,
        -- it stays on the rim and turns with it (the most common case: the hand hidden by the wheel)
        local d = derniere[nom]
        if d then d.vu = nil; d.pLoin = nil end   -- a frame without the hand does not count as "seen away"
        if d and jeu and d.w > 0.5 and horloge - d.t < TENUE_COLLEE_S then
          pts = collage.tourne(d.pts, jeu, -math.rad(car.steer - d.braquage))
        elseif d and horloge - d.t < TENUE_LIBRE_S then pts = d.pts end
      end
      if pts then
        for i = 1, 26 do P[i]:set(car.bodyTransform:transformPoint(q1:set(pts[i][1], pts[i][2], pts[i][3]))) end
        for _, o in ipairs(OS) do render.debugLine(P[o[1] + 1], P[o[2] + 1], PEAU, PEAU) end
        for i = 2, 26 do render.debugSphere(P[i], reglages.epaisseur * 0.5, PEAU) end
      end
    end
    modeDessin = 'room'
    return
  end
  -- When in doubt, the hands stay on the wheel: without a reliable position (transform being recomputed after a
  -- correction, tracking data arriving late), a hand that was holding the rim stays there and turns with it.
  local jeuSeul, tenues = car and volantJeu(car) or nil, 0
  if jeuSeul then
    for _, nom in ipairs({ 'gauche', 'droite' }) do
      local d = derniere[nom]
      if d and d.w > 0.5 and horloge - d.t < TENUE_COLLEE_S then
        local pts = collage.tourne(d.pts, jeuSeul, -math.rad(car.steer - d.braquage))
        for i = 1, 26 do P[i]:set(car.bodyTransform:transformPoint(q1:set(pts[i][1], pts[i][2], pts[i][3]))) end
        for _, o in ipairs(OS) do render.debugLine(P[o[1] + 1], P[o[2] + 1], PEAU, PEAU) end
        for i = 2, 26 do render.debugSphere(P[i], reglages.epaisseur * 0.5, PEAU) end
        tenues = tenues + 1
      end
    end
  end
  if tenues > 0 then
    if modeDessin ~= 'held' then note(string.format('hands held on the rim without a reliable position (transform ready %s, %d samples, data %.1f s old)', tostring(passagePret), nEch, agePiece)) end
    modeDessin = 'held'
    return
  end
  if modeDessin ~= 'fallback' then note(string.format('hands in fallback mode, attached to the head (transform ready %s, %d samples, data %.1f s old)', tostring(passagePret), nEch, agePiece)) end
  modeDessin = 'fallback'
  -- fallback: hands attached to the head, as long as the room -> car transform is not ready
  if not collage.frais(ageMains) then return end
  origine:set(sim.headsetPosition); look:set(sim.headsetLook):normalize(); up:set(sim.headsetUp):normalize()
  side:set(look):cross(up):normalize()
  for _, j in pairs(mains) do
    if j and #j >= 26 then
      for i = 1, 26 do P[i]:set(origine):addScaled(side, j[i][1]):addScaled(up, j[i][2]):addScaled(look, -j[i][3]) end
      for _, o in ipairs(OS) do render.debugLine(P[o[1] + 1], P[o[2] + 1], PEAU, PEAU) end
      for i = 2, 26 do render.debugSphere(P[i], reglages.epaisseur * 0.5, PEAU) end
    end
  end
end)

function script.windowMain(dt)
  ui.text('State: ' .. etat)
  ui.text(string.format('Room -> car transform: %s (%d samples)', passagePret and 'ready' or 'in progress', nEch))
  local r = piece and piece.repere_ok
  ui.text('Real wheel: ' .. ((not piece or not piece.volant) and 'not measured yet' or (r == false and 'has moved, measuring again' or (r and 'verified' or 'measured, not seen again yet'))))
  if ecart then ui.text(string.format('Offset game wheel - real wheel: %+.1f / %+.1f / %+.1f cm, %+.1f°', ecart.x * 100, ecart.y * 100, ecart.z * 100, math.deg(lacet or 0))) end
  reglages.avanceReel = ui.slider('##av', reglages.avanceReel * 100, -5, 10, 'Real wheel rim in front of the label: %.1f cm') / 100
  ui.text(string.format('Hands: left %s, right %s', mains.gauche and 'yes' or '—', mains.droite and 'yes' or '—'))
  if ui.checkbox('Align the wheel automatically', reglages.auto) then reglages.auto = not reglages.auto; essais = 0 end
  ui.text(string.format('Glued to the rim: left %s, right %s', poidsColle.gauche and string.format('%.0f %%', poidsColle.gauche * 100) or '—', poidsColle.droite and string.format('%.0f %%', poidsColle.droite * 100) or '—'))
  if ui.checkbox('Glue the hands onto the game rim', reglages.coller) then reglages.coller = not reglages.coller end
  if ui.checkbox('Show the hands', reglages.actif) then reglages.actif = not reglages.actif end
  if ui.checkbox('Show the markers (green circle = real wheel, red cross = game wheel)', reglages.reperes) then reglages.reperes = not reglages.reperes end
  if ui.button('Stop alignment') then reglages.auto = false; etat = 'automatic alignment off (recentre the view to get back to normal)' end
  ui.sameLine()
  if ui.button('Start over') then videPassage(); essais = 0 end
end
