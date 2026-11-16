cmake_minimum_required(VERSION 3.16)
project(tralive_sentencepiece LANGUAGES C CXX)

set(CMAKE_CXX_STANDARD 17)
set(CMAKE_POSITION_INDEPENDENT_CODE ON)
set(SPM_ENABLE_SHARED OFF CACHE BOOL "" FORCE)
set(SPM_ENABLE_TCMALLOC OFF CACHE BOOL "" FORCE)
set(SPM_BUILD_TEST OFF CACHE BOOL "" FORCE)
add_subdirectory("${SENTENCEPIECE_SRC}" sentencepiece EXCLUDE_FROM_ALL)

add_library(tralive_sentencepiece SHARED Tokenizer.cpp)
target_include_directories(tralive_sentencepiece PRIVATE "${SENTENCEPIECE_SRC}/src")
target_link_libraries(tralive_sentencepiece PRIVATE sentencepiece-static log android)
target_link_options(tralive_sentencepiece PRIVATE "-Wl,-z,max-page-size=16384" "-Wl,-z,common-page-size=16384")
