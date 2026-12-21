"""Publidata opening_hours parser: turns GPSEO collection schedules into dates.

Source of the data: the Publidata API (https://api.publidata.io/v2), which
powers GPSEO's official widget https://infos-dechets.gpseo.fr (instance 1294).

The parser is adapted from the Home Assistant integration kept for reference in
hacs_waste_collection_schedule-master/.../source/publidata_fr.py, with fixes:
- dates are computed at DAY level, so "off" exceptions really remove days
  (upstream uses dateutil exrule, which only removes identical timestamps);
- the date window is a parameter (upstream stops at now + 365 days);
- spacing variants found in GPSEO data ("Tu  [3]", "Jan, Apr") are normalised.

The browser has its own port of this logic in index.html (parseScheduleDates);
keep both in sync — they produce identical dates on all GPSEO sectors.
"""

import logging
import calendar
import re
from datetime import datetime, timedelta, timezone

from dateutil.rrule import DAILY, FR, MO, MONTHLY, SA, SU, TH, TU, WE, WEEKLY, rrule

log = logging.getLogger("publidata_schedule")

_CALENDAR_DAY_VERY_ABBR = {"Mo": MO, "Tu": TU, "We": WE, "Th": TH, "Fr": FR, "Sa": SA, "Su": SU}
_CALENDAR_MONTHS_ABBR = [m for m in calendar.month_abbr if m]


def _is_week_day(s):
    return any(day in s for day in _CALENDAR_DAY_VERY_ABBR)


def _parse_week_day(s):
    weekdays = []
    for day_of_week, nth_str in re.findall(r"([A-Za-z]{2})(?:\[(\d+(?:,\d+)*)\])?", s):
        if nth_str:
            weekdays.extend([_CALENDAR_DAY_VERY_ABBR[day_of_week](int(n)) for n in nth_str.split(",")])
        else:
            weekdays.append(_CALENDAR_DAY_VERY_ABBR[day_of_week])
    if not weekdays:
        raise ValueError(f"Invalid day format: {s}")
    return {"byweekday": weekdays}


def _is_time(s):
    return re.match(r"^(\d{2}:\d{2})|(24\/7)", s)


def _is_day_number(s):
    return bool(re.match(r"^(\d{1,2})([,-]\d{1,2})*$", s))


def _parse_day_number(s):
    return {"bymonthday": [int(day) for day in re.split("[,-]", s)]}


def _is_month(s):
    return any(month in s for month in _CALENDAR_MONTHS_ABBR)


def _parse_month(s):
    s = s.replace(":", "")
    if "-" in s:
        start_month, end_month = s.split("-")
        months = list(range(_CALENDAR_MONTHS_ABBR.index(start_month) + 1, _CALENDAR_MONTHS_ABBR.index(end_month) + 1))
    else:
        months = [_CALENDAR_MONTHS_ABBR.index(m) + 1 for m in s.split(",")]
    return {"bymonth": months}


def _is_year(s):
    return bool(re.match(r"^(\d{4})", s))


def _parse_year(s):
    if "-" in s:
        start_year, end_year = (int(y) for y in s.split("-"))
    elif "," in s:
        years = [int(y) for y in s.split(",")]
        start_year, end_year = min(years), max(years)
    else:
        start_year = end_year = int(s)
    return {
        "dtstart": datetime(start_year, 1, 1, tzinfo=timezone.utc),
        "until": datetime(end_year, 12, 31, 23, 59, 59, tzinfo=timezone.utc),
    }


def _parse_part(part):
    if _is_year(part):
        return _parse_year(part)
    if _is_month(part):
        return _parse_month(part)
    if _is_week_day(part):
        return _parse_week_day(part)
    if _is_day_number(part):
        return _parse_day_number(part)
    if _is_time(part):
        return {}
    raise ValueError(f"Invalid part: {part}")


def _parse_week_no(s):
    week_nos = []
    for sub in s.split(","):
        if "-" not in sub:
            week_nos.append(int(sub))
            continue
        weeks = sub.split("-")
        start_week = int(weeks[0])
        if "/" in weeks[1]:
            end_week, interval = int(weeks[1].split("/")[0]), int(weeks[1].split("/")[1])
        else:
            end_week, interval = int(weeks[1]), 1
        week_nos.extend(range(start_week, end_week + 1, interval))
    return {"byweekno": week_nos}


def _has_date_range(s):
    return bool(
        re.search(r"^(\d{4} \w+ \d{1,2})-(\d{4} \w+ \d{1,2})", s)
        or re.search(r"^(\w+ \d{1,2})-(\w+ \d{1,2})", s)
    )


def _extract_date_range(s):
    match = re.search(r"^(\d{4} \w+ \d{1,2}-\d{4} \w+ \d{1,2})(.*)", s)
    if match:
        return match.group(1), match.group(2).strip()
    match = re.search(r"^(\w+ \d{1,2}-\w+ \d{1,2})(.*)", s)
    if match:
        return match.group(1), match.group(2).strip()
    raise ValueError(f"Invalid date range: {s}")


def _parse_date_range(s, default_year):
    parts = s.split("-")
    if parts[0].strip().split()[0].isdigit() and len(parts[0].strip().split()[0]) == 4:
        start_date = datetime.strptime(parts[0] + " +0000", "%Y %b %d %z")
        end_date = datetime.strptime(parts[1] + " +0000", "%Y %b %d %z")
    else:
        start_date = datetime.strptime(f"{default_year} {parts[0]} +0000", "%Y %b %d %z")
        end_date = datetime.strptime(f"{default_year} {parts[1]} +0000", "%Y %b %d %z")
    return {"dtstart": start_date, "until": end_date}


def _parse_explicit_multi_dates(opening_hours):
    if not opening_hours:
        return []
    pattern = r"^(?:\d{4} [A-Za-z]{3} \d{1,2})(?:,\d{4} [A-Za-z]{3} \d{1,2})+(?: \d{2}:\d{2}-\d{2}:\d{2})?$"
    if not re.match(pattern, opening_hours.strip()):
        return []
    return [datetime.strptime(t + " +0000", "%Y %b %d %z") for t in re.findall(r"\d{4} [A-Za-z]{3} \d{1,2}", opening_hours)]


def parse_schedule(schedule, default_start=None, default_until=None):
    """Turn one Publidata schedule into a dateutil rrule.

    default_start / default_until (tz-aware datetimes) bound the rule when the
    schedule has no start_at / end_at. Without them we fall back to the
    historical behaviour of the Home Assistant source (now -> now + 365 days),
    which silently truncates any longer date window.
    """
    start_date = (
        datetime.strptime(schedule["start_at"], "%Y-%m-%dT%H:%M:%S.%f%z") if schedule["start_at"] else default_start
    )
    fallback_end = default_until or (datetime.now(timezone.utc) + timedelta(days=365))
    if schedule["end_at"]:
        end_date = min(datetime.strptime(schedule["end_at"], "%Y-%m-%dT%H:%M:%S.%f%z"), fallback_end)
    else:
        end_date = fallback_end

    # Normalise spacing variants seen in GPSEO data: "Tu  [3]" -> "Tu[3]", "Jan, Apr" -> "Jan,Apr".
    opening_hours = re.sub(r"\b([A-Z][a-z])\s+\[", r"\1[", schedule["opening_hours"].strip())
    opening_hours = re.sub(r",\s+", ",", opening_hours)
    opening_hours = re.sub(r"\s+", " ", opening_hours)
    kwargs = {"freq": MONTHLY, "dtstart": start_date, "until": end_date}

    if _has_date_range(opening_hours):
        date_range, opening_hours = _extract_date_range(opening_hours)
        default_year = start_date.year if start_date else datetime.now(timezone.utc).year
        kwargs.update(_parse_date_range(date_range, default_year))

    parts = opening_hours.split()
    has_rule_part = False
    while parts:
        part = parts.pop(0)
        if part == "week":
            kwargs["freq"] = WEEKLY
            kwargs.update(_parse_week_no(parts.pop(0)))
            has_rule_part = True
        elif part.startswith(("off", '"')):
            continue
        else:
            kwargs.update(_parse_part(part))
            has_rule_part = True

    if not has_rule_part and _has_date_range(schedule["opening_hours"]):
        kwargs["freq"] = DAILY

    return rrule(**kwargs)


def compute_dates_in_range(schedules, range_start, range_end):
    """Expand opening_hours schedules into concrete ISO dates within [range_start, range_end].

    Works at DATE level, not datetime: a regular rule starting at 05:00 and an
    "off" exception at 00:00 describe the same day, but a dateutil exrule only
    removes occurrences with the exact same timestamp, so holiday exceptions
    were never applied. Here we collect included and excluded days separately.
    """
    start_dt = datetime.combine(range_start, datetime.min.time(), tzinfo=timezone.utc)
    end_dt = datetime.combine(range_end, datetime.max.time(), tzinfo=timezone.utc)
    included = set()
    excluded = set()

    for schedule in schedules:
        schedule_type = schedule.get("schedule_type")
        if schedule_type in ("regular", "exception"):
            target = included
        elif schedule_type in ("closed", "closing_exception"):
            target = excluded
        else:
            continue
        try:
            rule = parse_schedule(schedule, default_start=start_dt, default_until=end_dt)
            days = {o.date() for o in rule.between(start_dt, end_dt, inc=True)}
        except Exception as exc:
            days = {d.date() for d in _parse_explicit_multi_dates(schedule.get("opening_hours", ""))}
            if not days:
                log.warning(
                    "unparsable schedule id=%s type=%s opening_hours=%r: %s",
                    schedule.get("id"), schedule_type, schedule.get("opening_hours"), exc,
                )
        target.update(d for d in days if range_start <= d <= range_end)

    return sorted(d.isoformat() for d in included - excluded)
