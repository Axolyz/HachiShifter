#pragma once

#include <cmath>
#include <string>

#if defined(__APPLE__)
 #include <cerrno>
 #include <cctype>
 #include <cstdlib>
 #include <locale.h>
 #include <xlocale.h>
#else
 #include <charconv>
#endif

namespace hachi
{
inline bool parseFiniteDecimal(const std::string& text, double& value)
{
#if defined(__APPLE__)
    // Floating-point from_chars requires macOS 26. Keep the format independent
    // of the system locale and accept only a complete decimal token.
    if (text.empty() || text.front() == '+' || std::isspace(static_cast<unsigned char>(text.front()))
        || text.find_first_of("xX") != std::string::npos)
        return false;
    static const auto decimalLocale = newlocale(LC_NUMERIC_MASK, "C", nullptr);
    if (decimalLocale == nullptr) return false;

    char* end = nullptr;
    errno = 0;
    const auto parsed = strtod_l(text.c_str(), &end, decimalLocale);
    // strtod_l may report ERANGE for a representable subnormal as well.
    if (end != text.data() + text.size() || !std::isfinite(parsed) || (errno == ERANGE && parsed == 0.0))
        return false;
    value = parsed;
    return true;
#else
    const auto end = text.data() + text.size();
    const auto result = std::from_chars(text.data(), end, value);
    return result.ec == std::errc{} && result.ptr == end && std::isfinite(value);
#endif
}
}
