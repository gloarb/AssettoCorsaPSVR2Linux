add_executable(psvr2_mains main.cpp)
target_include_directories(psvr2_mains PRIVATE ${CMAKE_SOURCE_DIR}/src/xrt/tracking/hand/mercury)
target_link_libraries(psvr2_mains PRIVATE t_ht_mercury aux_util aux_tracking aux_os aux_math)
