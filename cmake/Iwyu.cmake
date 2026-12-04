include_guard(GLOBAL)

# ==============================================================================
# include-what-you-use (IWYU) 编译期头文件依赖分析模块
#
# 仅在顶层工程构建且显式开启 MY_PROJECT_ENABLE_IWYU=ON 时生效；
# 当本仓库作为子模块被外部工程通过 add_subdirectory() 引入时零副作用。
# ==============================================================================

function(my_project_enable_iwyu target_name)
    if(NOT MY_PROJECT_ENABLE_IWYU OR NOT MY_PROJECT_IS_TOP_LEVEL)
        return()
    endif()

    find_program(MY_PROJECT_IWYU_EXECUTABLE NAMES include-what-you-use)
    if(NOT MY_PROJECT_IWYU_EXECUTABLE)
        message(FATAL_ERROR
            "[my_project] MY_PROJECT_ENABLE_IWYU=ON requires 'include-what-you-use' in PATH.\n"
            "Install hint (Ubuntu/Debian): sudo apt-get install -y iwyu")
    endif()

    if(NOT DEFINED MY_PROJECT_IWYU_SUPPORTS_CXX17NS)
        execute_process(
            COMMAND "${MY_PROJECT_IWYU_EXECUTABLE}" -Xiwyu --help
            OUTPUT_VARIABLE _iwyu_help_out
            ERROR_VARIABLE _iwyu_help_err
            OUTPUT_STRIP_TRAILING_WHITESPACE
            ERROR_STRIP_TRAILING_WHITESPACE
        )
        set(_iwyu_help "${_iwyu_help_out}\n${_iwyu_help_err}")
        if(_iwyu_help MATCHES "--cxx17ns")
            set(MY_PROJECT_IWYU_SUPPORTS_CXX17NS TRUE CACHE INTERNAL
                "Whether include-what-you-use supports --cxx17ns")
        else()
            set(MY_PROJECT_IWYU_SUPPORTS_CXX17NS FALSE CACHE INTERNAL
                "Whether include-what-you-use supports --cxx17ns")
        endif()
    endif()

    set(_iwyu_cmd "${MY_PROJECT_IWYU_EXECUTABLE}")
    if(EXISTS "${PROJECT_SOURCE_DIR}/.iwyu.imp")
        list(APPEND _iwyu_cmd
            "-Xiwyu"
            "--mapping_file=${PROJECT_SOURCE_DIR}/.iwyu.imp"
        )
    endif()
    if(MY_PROJECT_IWYU_SUPPORTS_CXX17NS)
        list(APPEND _iwyu_cmd "-Xiwyu" "--cxx17ns")
    endif()
    list(APPEND _iwyu_cmd
        "-Xiwyu" "--check_also=${PROJECT_SOURCE_DIR}/include/*"
        "-Xiwyu" "--check_also=${PROJECT_SOURCE_DIR}/src/*"
        "-Wno-unknown-warning-option"
        "-Wno-error=unknown-warning-option"
    )

    message(STATUS "[my_project] Enabling include-what-you-use on '${target_name}': ${MY_PROJECT_IWYU_EXECUTABLE}")
    set_target_properties(${target_name} PROPERTIES
        CXX_INCLUDE_WHAT_YOU_USE "${_iwyu_cmd}"
    )
endfunction()
