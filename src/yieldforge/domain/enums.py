"""Domain enumerations matching API_SPECIFICATION.md contracts."""

from __future__ import annotations

from enum import IntEnum, StrEnum


class DayCount(StrEnum):
    """Supported day-count conventions."""

    ACT_365F = "ACT_365F"
    ACT_360 = "ACT_360"
    THIRTY_360_BOND = "THIRTY_360_BOND"
    THIRTY_360_US = "THIRTY_360_US"
    THIRTY_E_30 = "THIRTY_E_30"
    ACT_ACT_ISDA = "ACT_ACT_ISDA"
    ACT_ACT_ICMA = "ACT_ACT_ICMA"


class BusinessDayConvention(StrEnum):
    """Supported business-day adjustment conventions."""

    FOLLOWING = "FOLLOWING"
    MODIFIED_FOLLOWING = "MODIFIED_FOLLOWING"
    PRECEDING = "PRECEDING"
    UNADJUSTED = "UNADJUSTED"


class Frequency(IntEnum):
    """Supported coupon compounding frequencies (payments per year)."""

    ANNUAL = 1
    SEMI_ANNUAL = 2
    QUARTERLY = 4
    MONTHLY = 12


class StubRule(StrEnum):
    """Supported coupon schedule stub placement rules."""

    SHORT_FIRST = "SHORT_FIRST"
    LONG_FIRST = "LONG_FIRST"
    SHORT_LAST = "SHORT_LAST"
    LONG_LAST = "LONG_LAST"


class BondStructure(StrEnum):
    """Supported bond coupon/principal structures."""

    FIXED = "FIXED"
    ZERO = "ZERO"
    STEPPED = "STEPPED"
    AMORTIZING = "AMORTIZING"


class Interpolation(StrEnum):
    """Supported zero-curve interpolation methods."""

    LINEAR_ZERO = "LINEAR_ZERO"
    LOGLINEAR_DF = "LOGLINEAR_DF"


class EngineType(StrEnum):
    """Pricing execution engine selection."""

    REFERENCE = "reference"
    FAST = "fast"
