"""Change Impact Copilot."""

import platform

# Works around https://github.com/python/cpython/issues/163380: on Windows, `platform` asks WMI in
# a native thread that can crash Python when it exits (code 0xC0000005). The libraries under the
# Anthropic SDK call `platform`. Without `_wmi`, it uses its own fallback, with the same results.
# This is here because the package is imported before all of its modules and their libraries.
# Remove it when every Python version that we support has the fix.
if hasattr(platform, "_wmi"):  # an internal detail, missing or None on other systems
    platform._wmi = None
