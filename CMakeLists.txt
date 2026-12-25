cmake_minimum_required(VERSION 3.24)
if(POLICY CMP0141)
    cmake_policy(SET CMP0141 NEW)
endif()
set(CMAKE_MSVC_DEBUG_INFORMATION_FORMAT "$<$<CONFIG:Debug,RelWithDebInfo>:Embedded>")
set(CMAKE_TRY_COMPILE_CONFIGURATION Release)
project(LuigisMansion2Native LANGUAGES C CXX)

if(WIN32)
    if(NOT MSVC OR NOT MSVC_CXX_ARCHITECTURE_ID STREQUAL "x64")
        message(FATAL_ERROR "Use the Windows x64 MSVC toolchain")
    endif()
elseif(NOT CMAKE_SYSTEM_NAME MATCHES "^(Linux|Android)$")
    message(FATAL_ERROR "Supported systems are Windows, Linux and Android")
elseif(NOT CMAKE_SIZEOF_VOID_P EQUAL 8 OR
       NOT CMAKE_SYSTEM_PROCESSOR MATCHES "^(AMD64|amd64|x86_64|aarch64|arm64)$")
    message(FATAL_ERROR "Use an x86-64 or ARM64 toolchain")
endif()
if(CMAKE_SYSTEM_PROCESSOR MATCHES "^(aarch64|arm64)$")
    set(LGM2_ARM64 ON)
else()
    set(LGM2_ARM64 OFF)
endif()

set(CMAKE_C_STANDARD 17)
set(CMAKE_C_STANDARD_REQUIRED ON)
set(CMAKE_CXX_STANDARD 20)
set(CMAKE_CXX_STANDARD_REQUIRED ON)

set(UPSTREAM "${CMAKE_CURRENT_SOURCE_DIR}/build/upstream/clockwork-master")
set(GENERATED "${CMAKE_CURRENT_SOURCE_DIR}/generated/lm2-eur")
set(RUNTIME "${CMAKE_CURRENT_BINARY_DIR}/runtime")
find_package(Python3 REQUIRED COMPONENTS Interpreter)
find_package(Threads REQUIRED)
if(WIN32)
    set(LGM2_SHA256_LIBRARY bcrypt)
elseif(LGM2_ARM64)
    set(LGM2_SHA256_LIBRARY "")
else()
    find_package(OpenSSL REQUIRED COMPONENTS Crypto)
    set(LGM2_SHA256_LIBRARY OpenSSL::Crypto)
endif()
if(WIN32)
    set(SDL3_DIR "${CMAKE_CURRENT_SOURCE_DIR}/build/upstream/SDL3-3.4.0/cmake")
    find_package(SDL3 REQUIRED CONFIG COMPONENTS SDL3)
else()
    set(SDL_SOURCE "${CMAKE_CURRENT_SOURCE_DIR}/build/upstream/SDL3-3.4.0-linux")
    if(NOT EXISTS "${SDL_SOURCE}/CMakeLists.txt")
        message(FATAL_ERROR "Run tools/prepare_linux.py before configuring the Linux build")
    endif()
    if(ANDROID) # SDL's Java activity loads libSDL3.so itself
        set(SDL_SHARED ON CACHE BOOL "Build a shared SDL library")
        set(SDL_STATIC OFF CACHE BOOL "Build a static SDL library")
    else()
        set(SDL_SHARED OFF CACHE BOOL "Build a shared SDL library")
        set(SDL_STATIC ON CACHE BOOL "Build a static SDL library")
    endif()
    add_subdirectory("${SDL_SOURCE}" "${CMAKE_CURRENT_BINARY_DIR}/sdl" EXCLUDE_FROM_ALL)
endif()

if(LGM2_ARM64)
    set(LGM2_SSE2NEON "${CMAKE_CURRENT_SOURCE_DIR}/build/upstream/sse2neon-1.8.0")
    if(NOT EXISTS "${LGM2_SSE2NEON}/sse2neon.h")
        message(FATAL_ERROR "Run tools/prepare_linux.py before configuring the ARM64 build")
    endif()
    include_directories(SYSTEM "${LGM2_SSE2NEON}")
endif()

set_property(DIRECTORY APPEND PROPERTY CMAKE_CONFIGURE_DEPENDS tools/prepare_runtime.py)
execute_process(
    COMMAND "${Python3_EXECUTABLE}" "${CMAKE_CURRENT_SOURCE_DIR}/tools/prepare_runtime.py" "${UPSTREAM}" "${RUNTIME}"
    COMMAND_ERROR_IS_FATAL ANY
)

file(GLOB GAME_CODE CONFIGURE_DEPENDS "${GENERATED}/*.c")
option(LGM2_RUNTIME_TEST_ONLY "Build the runtime with a synthetic entry point for CI" OFF)
if(LGM2_RUNTIME_TEST_ONLY)
    set(GAME_CODE tests/recomp_stub.c)
elseif(NOT GAME_CODE)
    message(FATAL_ERROR "Generate the game code with the ARM recompiler first")
endif()

add_library(game_code OBJECT ${GAME_CODE})
target_include_directories(game_code PRIVATE "${RUNTIME}/include" "${GENERATED}")
target_compile_definitions(game_code PRIVATE RECOMP_TRACE_CALLS)
option(LGM2_FAST_BUILD "Skip optimization of generated code for first boot diagnosis" ON)
if(MSVC)
    target_compile_options(game_code PRIVATE /bigobj /fp:precise /w)
    if(LGM2_FAST_BUILD)
        target_compile_options(game_code PRIVATE /Od)
    endif()
else()
    target_compile_options(game_code PRIVATE -ffp-contract=off -fwrapv -w)
    if(LGM2_FAST_BUILD)
        target_compile_options(game_code PRIVATE -O0)
    else()
        target_compile_options(game_code PRIVATE -O1)
    endif()
endif()

set(RUNTIME_FILES
    arm_ops.c
    audio/bcstm.cpp
    audio/dsp_hle.cpp
    dump.cpp
    frontend/sdl.cpp
    frontend/settings.cpp
    hle/apt.cpp
    hle/cecd.cpp
    hle/cfg.cpp
    hle/dsp.cpp
    hle/err.cpp
    hle/frd.cpp
    hle/fs.cpp
    hle/gsp.cpp
    hle/hid.cpp
    hle/offline.cpp
    hle/ptm.cpp
    hle/service.cpp
    hle/srv.cpp
    hle/stubs.cpp
    hle/uds.cpp
    hle/y2r.cpp
    kernel/kernel.cpp
    kernel/svc.cpp
    level5.cpp
    loader.cpp
    log.cpp
    memory.cpp
    mods.cpp
    net/air.cpp
    net/relay.cpp
    platform.cpp
    video/gpu/gpu.cpp
    video/lighting.cpp
    video/pica.cpp
    video/raster.cpp
    video/shader.cpp
    video/texture.cpp
    video/transfer.cpp
    video/upscale.cpp
    video/widescreen.cpp
)
list(TRANSFORM RUNTIME_FILES PREPEND "${RUNTIME}/src/")

set(IMGUI "${UPSTREAM}/runtime/third_party/imgui")
add_library(lm2_imgui STATIC
    "${IMGUI}/imgui.cpp"
    "${IMGUI}/imgui_draw.cpp"
    "${IMGUI}/imgui_tables.cpp"
    "${IMGUI}/imgui_widgets.cpp"
    "${IMGUI}/backends/imgui_impl_sdl3.cpp"
    "${IMGUI}/backends/imgui_impl_sdlrenderer3.cpp"
)
target_include_directories(lm2_imgui PUBLIC "${IMGUI}" "${IMGUI}/backends")
target_link_libraries(lm2_imgui PUBLIC SDL3::SDL3)

if(ANDROID)
    add_library(LuigisMansion2 SHARED src/android_setup.cpp)
    set_target_properties(LuigisMansion2 PROPERTIES OUTPUT_NAME main)
else()
    add_executable(LuigisMansion2)
endif()
target_sources(LuigisMansion2 PRIVATE src/main.cpp src/lm2_services.cpp src/shared_font.cpp src/save_storage.cpp
    src/controls_menu.cpp src/touch_controls.cpp tests/save_crc.cpp ${RUNTIME_FILES})
target_include_directories(LuigisMansion2 PRIVATE "${RUNTIME}/include" "${RUNTIME}/src" src tests)
target_link_libraries(LuigisMansion2 PRIVATE game_code lm2_imgui Threads::Threads)
if(WIN32)
    target_compile_definitions(LuigisMansion2 PRIVATE NOMINMAX _CRT_SECURE_NO_WARNINGS)
    target_compile_options(LuigisMansion2 PRIVATE /W3 /utf-8)
    target_link_libraries(LuigisMansion2 PRIVATE ws2_32 ${LGM2_SHA256_LIBRARY})
else()
    target_link_libraries(LuigisMansion2 PRIVATE ${LGM2_SHA256_LIBRARY} m)
endif()
if(LGM2_ARM64)
    target_compile_definitions(LuigisMansion2 PRIVATE LGM2_BUILTIN_SHA256)
endif()

if(WIN32)
    find_program(LGM2_DXC dxc HINTS "${CMAKE_CURRENT_SOURCE_DIR}/build/upstream/dxc-1.8.2505.1/bin/x64" NO_DEFAULT_PATH)
else()
    find_program(LGM2_DXC dxc HINTS "${CMAKE_CURRENT_SOURCE_DIR}/build/upstream/dxc-linux-1.8.2505.1/bin" NO_DEFAULT_PATH)
endif()
if(NOT CMAKE_HOST_SYSTEM_PROCESSOR MATCHES "^(AMD64|amd64|x86_64)$")
    set(LGM2_DXC "") # the pinned compiler is an x64 program
endif()
if(LGM2_DXC AND EXISTS "${LGM2_DXC}")
    set(GPU_VERTEX_HEADER "${CMAKE_CURRENT_BINARY_DIR}/lm2_gpu_vertex.inc")
    add_custom_command(OUTPUT "${GPU_VERTEX_HEADER}"
        COMMAND "${Python3_EXECUTABLE}" "${CMAKE_CURRENT_SOURCE_DIR}/tools/compile_gpu_vertex.py"
                "${LGM2_DXC}" "${CMAKE_CURRENT_SOURCE_DIR}/src/pica_gpu_vertex.hlsl"
                "${CMAKE_CURRENT_SOURCE_DIR}/src/pica_lcd_blit.hlsl" "${GPU_VERTEX_HEADER}"
        DEPENDS tools/compile_gpu_vertex.py src/pica_gpu_vertex.hlsl src/pica_lcd_blit.hlsl
        VERBATIM
    )
    target_sources(LuigisMansion2 PRIVATE "${GPU_VERTEX_HEADER}")
    target_include_directories(LuigisMansion2 PRIVATE "${CMAKE_CURRENT_BINARY_DIR}")
    target_compile_definitions(LuigisMansion2 PRIVATE LGM2_GPU_VERTEX_SHADER)
    get_filename_component(DXC_BIN "${LGM2_DXC}" DIRECTORY)
    get_filename_component(DXC_SDK "${DXC_BIN}/../.." ABSOLUTE)
    if(WIN32)
        set(DXC_HEADERS "${DXC_SDK}/inc")
        set(DXC_LIBRARY "${DXC_BIN}/dxcompiler.dll")
    else()
        get_filename_component(DXC_SDK "${DXC_BIN}/.." ABSOLUTE)
        set(DXC_HEADERS "${DXC_SDK}/include/dxc")
        set(DXC_LIBRARY "${DXC_SDK}/lib/libdxcompiler.so")
    endif()
    # DXC runs on the build machine. Only x64 has a compiler library to ship with the game.
    if(NOT LGM2_ARM64 AND EXISTS "${DXC_HEADERS}/dxcapi.h" AND EXISTS "${DXC_LIBRARY}")
        target_sources(LuigisMansion2 PRIVATE src/pica_shader_spirv.cpp)
        target_include_directories(LuigisMansion2 PRIVATE "${DXC_HEADERS}")
        target_compile_definitions(LuigisMansion2 PRIVATE LGM2_GPU_SPECIALIZED)
        add_custom_command(TARGET LuigisMansion2 POST_BUILD
            COMMAND "${CMAKE_COMMAND}" -E copy_if_different "${DXC_LIBRARY}" "$<TARGET_FILE_DIR:LuigisMansion2>"
        )
        foreach(DXC_NOTICE LICENSE-LLVM.txt LICENSE-MIT.txt LICENSE-MS.txt)
            if(EXISTS "${DXC_SDK}/${DXC_NOTICE}")
                configure_file("${DXC_SDK}/${DXC_NOTICE}" "dxc-licenses/${DXC_NOTICE}" COPYONLY)
            endif()
        endforeach()
        message(STATUS "Vulkan vertex shader compilation enabled")
    else()
        message(STATUS "No DXC library for this target. Vulkan will use CPU vertex processing where needed.")
    endif()
else()
    message(STATUS "DXC missing. Building with the default Vulkan shaders.")
endif()
if(ANDROID AND LGM2_DXC) # vertex programs become Vulkan shaders on the phone, with the NDK's shaderc
    set(LGM2_SHADERC "${CMAKE_CURRENT_SOURCE_DIR}/build/upstream/shaderc-android")
    if(NOT EXISTS "${LGM2_SHADERC}/libshaderc.a")
        message(FATAL_ERROR "Run scripts/build_android.sh, which builds shaderc first")
    endif()
    target_sources(LuigisMansion2 PRIVATE src/pica_shader_spirv.cpp)
    target_include_directories(LuigisMansion2 PRIVATE "${CMAKE_ANDROID_NDK}/sources/third_party/shaderc/libshaderc/include")
    target_compile_definitions(LuigisMansion2 PRIVATE LGM2_GPU_SPECIALIZED LGM2_SHADERC)
    target_link_libraries(LuigisMansion2 PRIVATE "${LGM2_SHADERC}/libshaderc.a")
endif()
if(WIN32)
    add_custom_command(TARGET LuigisMansion2 POST_BUILD
        COMMAND "${CMAKE_COMMAND}" -E copy_if_different "$<TARGET_FILE:SDL3::SDL3>" "$<TARGET_FILE_DIR:LuigisMansion2>"
    )
endif()

if(ANDROID)
    return()
endif()

enable_testing()
add_executable(lm2_sha256_test tests/sha256.cpp)
target_include_directories(lm2_sha256_test PRIVATE src)
add_test(NAME lm2_sha256 COMMAND lm2_sha256_test)
add_executable(lm2_touch_test tests/touch_controls.cpp src/touch_controls.cpp)
target_include_directories(lm2_touch_test PRIVATE "${RUNTIME}/include" "${RUNTIME}/src" src)
target_link_libraries(lm2_touch_test PRIVATE SDL3::SDL3)
add_test(NAME lm2_touch_controls COMMAND lm2_touch_test)
add_test(NAME lm2_launch_help COMMAND LuigisMansion2 --help)
if(NOT LGM2_RUNTIME_TEST_ONLY)
    add_test(NAME lm2_save_crc
        COMMAND LuigisMansion2 --verify-crc "${CMAKE_CURRENT_SOURCE_DIR}/extracted/LM2-EUR.cxi"
    )
endif()

set(PICA_SHADER_REFERENCE "${UPSTREAM}/runtime/src/video/shader.cpp")
set_source_files_properties("${PICA_SHADER_REFERENCE}" PROPERTIES COMPILE_DEFINITIONS "run_shader=run_shader_reference")
add_executable(lm2_vertex_test tests/pica_vertex.cpp "${PICA_SHADER_REFERENCE}" "${RUNTIME}/src/video/shader.cpp")
target_include_directories(lm2_vertex_test PRIVATE "${RUNTIME}/include" "${RUNTIME}/src" src)
target_compile_definitions(lm2_vertex_test PRIVATE NOMINMAX)
add_test(NAME lm2_pica_vertex COMMAND lm2_vertex_test)

set(LGM2_XBYAK "${CMAKE_CURRENT_SOURCE_DIR}/build/upstream/xbyak-df112862583c2d327c1d9782fd28f53aa675f11d")
if(NOT LGM2_ARM64 AND EXISTS "${LGM2_XBYAK}/xbyak/xbyak.h")
    foreach(target LuigisMansion2 lm2_vertex_test)
        target_sources(${target} PRIVATE src/pica_shader_jit.cpp)
        target_include_directories(${target} PRIVATE "${LGM2_XBYAK}")
        target_compile_definitions(${target} PRIVATE LGM2_VERTEX_JIT)
    endforeach()
endif()
