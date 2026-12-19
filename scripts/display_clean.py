"""Display-time title/location cleanup (mirrors clean.js)."""
import re

COUNTRY = {
    "US": "United States", "USA": "United States", "UK": "United Kingdom", "GB": "United Kingdom",
    "THA": "Thailand", "TH": "Thailand", "BRA": "Brazil", "BR": "Brazil", "IND": "India", "IN": "India",
    "ARE": "United Arab Emirates", "AE": "United Arab Emirates", "NLD": "Netherlands", "NL": "Netherlands",
    "ROU": "Romania", "RO": "Romania", "CAN": "Canada", "CA": "Canada", "AUS": "Australia", "AU": "Australia",
    "DEU": "Germany", "DE": "Germany", "FRA": "France", "FR": "France", "ESP": "Spain", "ES": "Spain",
    "ITA": "Italy", "IT": "Italy", "MEX": "Mexico", "MX": "Mexico", "SGP": "Singapore", "SG": "Singapore",
    "JPN": "Japan", "JP": "Japan", "KOR": "South Korea", "KR": "South Korea", "ISR": "Israel", "IL": "Israel",
    "IRL": "Ireland", "IE": "Ireland", "POL": "Poland", "PL": "Poland", "CZE": "Czechia", "CZ": "Czechia",
    "CHE": "Switzerland", "CH": "Switzerland", "AUT": "Austria", "AT": "Austria", "BEL": "Belgium", "BE": "Belgium",
    "PRT": "Portugal", "PT": "Portugal", "SWE": "Sweden", "SE": "Sweden", "NOR": "Norway", "NO": "Norway",
    "DNK": "Denmark", "DK": "Denmark", "FIN": "Finland", "FI": "Finland", "NZL": "New Zealand", "NZ": "New Zealand",
    "ZAF": "South Africa", "ZA": "South Africa", "PHL": "Philippines", "PH": "Philippines",
    "COL": "Colombia", "CO": "Colombia", "ARG": "Argentina", "AR": "Argentina", "CHL": "Chile", "CL": "Chile",
    "TUR": "Turkey", "TR": "Turkey", "GRC": "Greece", "GR": "Greece", "HUN": "Hungary", "HU": "Hungary",
    "IDN": "Indonesia", "ID": "Indonesia", "MYS": "Malaysia", "MY": "Malaysia", "VNM": "Vietnam", "VN": "Vietnam",
    "TWN": "Taiwan", "TW": "Taiwan", "HKG": "Hong Kong", "HK": "Hong Kong",
}

US_STATES = {
    "AL", "AK", "AZ", "AR", "CA", "CO", "CT", "DE", "FL", "GA", "HI", "ID", "IL", "IN", "IA", "KS", "KY", "LA",
    "ME", "MD", "MA", "MI", "MN", "MS", "MO", "MT", "NE", "NV", "NH", "NJ", "NM", "NY", "NC", "ND", "OH", "OK",
    "OR", "PA", "RI", "SC", "SD", "TN", "TX", "UT", "VT", "VA", "WA", "WV", "WI", "WY", "DC",
}


def clean_title(title: str) -> str:
    return re.sub(r"^\s*\*+\s*", "", str(title or "")).strip()


def is_remote(text: str) -> bool:
    return bool(re.match(r"(?i)^remote([\s-].*)?$", str(text or "").strip()))


def looks_like_street(part: str) -> bool:
    return bool(re.search(r"\d", part) or re.search(
        r"(?i)\b(street|st\.|avenue|ave\.|road|rd\.|drive|dr\.|blvd|boulevard|lane|ln\.|way|court|ct\.|floor|bldg|building|suite|plot|park|moo|level|block|wtc)\b",
        part,
    ))


def looks_like_city(part: str) -> bool:
    if not part or is_remote(part) or looks_like_street(part):
        return False
    if re.match(r"(?i)^(client site|headquarters|hq)$", part):
        return False
    key = part.upper()
    if re.match(r"^[A-Z]{2,3}$", part) and (key in COUNTRY or key in US_STATES):
        return False
    return bool(re.search(r"[A-Za-z]", part))


def country_name(code_or_name: str) -> str:
    key = str(code_or_name or "").strip().upper()
    if key in COUNTRY:
        return COUNTRY[key]
    if re.search(r"(?i)united states|usa|u\.s\.", code_or_name or ""):
        return "United States"
    if re.search(r"(?i)united kingdom|great britain", code_or_name or ""):
        return "United Kingdom"
    return str(code_or_name or "").strip()


METRO_CANON = {
    "new york": "New York, United States",
    "new york city": "New York, United States",
    "new york city, ny": "New York, United States",
    "new york city, new york": "New York, United States",
    "new york, ny": "New York, United States",
    "new york, new york": "New York, United States",
    "new york, new york, united states": "New York, United States",
    "new york, new york, united states of america": "New York, United States",
    "new york, united states": "New York, United States",
    "nyc": "New York, United States",
    "nyc headquarters": "New York, United States",
    "new york city hq": "New York, United States",
    "san francisco": "San Francisco, United States",
    "san francisco, ca": "San Francisco, United States",
    "san francisco, california": "San Francisco, United States",
    "san francisco, california, united states": "San Francisco, United States",
    "los angeles": "Los Angeles, United States",
    "los angeles, ca": "Los Angeles, United States",
    "chicago": "Chicago, United States",
    "chicago, il": "Chicago, United States",
    "austin": "Austin, United States",
    "austin, tx": "Austin, United States",
    "boston": "Boston, United States",
    "boston, ma": "Boston, United States",
    "seattle": "Seattle, United States",
    "seattle, wa": "Seattle, United States",
    "denver": "Denver, United States",
    "denver, co": "Denver, United States",
    "london": "London, United Kingdom",
    "london, uk": "London, United Kingdom",
    "london, united kingdom": "London, United Kingdom",
    "toronto": "Toronto, Canada",
    "toronto, on": "Toronto, Canada",
    "toronto, ontario, canada": "Toronto, Canada",
}

SECTOR_PARENT = {
    "residential technology": "Residential",
    "apartment": "Residential",
    "construction (hardware)": "Construction Technology",
    "construction (software)": "Construction Technology",
    "cre technology": "CRE Technology",
    "office": "Office",
    "hotel": "Hospitality",
    "industrial": "Industrial",
    "retail": "Retail",
}


def canonicalize_metro(label: str) -> str:
    key = re.sub(r"\s+", " ", str(label or "").strip().lower())
    if not key:
        return ""
    if key in METRO_CANON:
        return METRO_CANON[key]
    stripped = re.sub(r"\s*\(.*?\)\s*", "", key).strip()
    stripped = re.sub(r"\s+hq$", "", stripped, flags=re.I).strip()
    if stripped in METRO_CANON:
        return METRO_CANON[stripped]
    return label


def sector_parent(label: str) -> str:
    n = normalize_sector(label)
    if not n:
        return ""
    return SECTOR_PARENT.get(n.lower(), "")


def sector_matches(job_sector_labels, filter_label: str) -> bool:
    want = normalize_sector(filter_label).lower()
    if not want:
        return False
    for raw in job_sector_labels or []:
        n = normalize_sector(raw)
        if not n:
            continue
        key = n.lower()
        if key == want:
            return True
        if sector_parent(n).lower() == want:
            return True
        if key.startswith(want + " "):
            return True
    return False


def clean_location(raw: str) -> str:
    text = str(raw or "").strip()
    if not text:
        return ""
    if is_remote(text) or re.match(r"(?i)^remote-", text):
        return "Remote"

    if "|" in text:
        parts = [p.strip() for p in text.split("|") if p.strip()]
        country = ""
        city = ""
        if parts and (parts[0].upper() in COUNTRY or re.match(r"^[A-Z]{2,3}$", parts[0])):
            country = country_name(parts[0])
        for p in parts[1:]:
            if p.upper() in US_STATES and country == "United States":
                continue
            if looks_like_city(p):
                city = re.sub(r"\s*\(.*?\)\s*", "", p).strip()
                break
        if not city:
            for p in reversed(parts):
                if looks_like_city(p):
                    city = re.sub(r"\s*\(.*?\)\s*", "", p).strip()
                    break
        if city and country:
            return canonicalize_metro(f"{city}, {country}")
        if city:
            return canonicalize_metro(city)
        if country:
            return country
        return ", ".join(p for p in parts if not looks_like_street(p))[:2] or text

    if text.upper() in COUNTRY or re.match(r"(?i)^(united states|usa|u\.s\.|united kingdom)$", text):
        return country_name(text)

    cleaned = re.sub(r"\s*\(.*?\)\s*", "", text).strip()
    if is_remote(cleaned):
        return "Remote"
    bits = [p.strip() for p in cleaned.split(",") if p.strip()]
    if len(bits) >= 2:
        city = bits[0]
        country = bits[-1]
        if len(bits) >= 3 and bits[1].upper() in US_STATES:
            country = "United States"
        elif country.upper() in US_STATES:
            country = "United States"
        else:
            country = country_name(country)
        if looks_like_city(city):
            return canonicalize_metro(f"{city}, {country}")
    return canonicalize_metro(cleaned)


def normalize_sector(label: str) -> str:
    raw = str(label or "").strip()
    if not raw or re.match(r"(?i)^all types$", raw):
        return ""
    titled = re.sub(r"\w\S*", lambda m: m.group(0)[:1].upper() + m.group(0)[1:].lower(), raw)
    titled = re.sub(r"\b(And|Or|Of|The)\b", lambda m: m.group(0).lower(), titled)
    titled = re.sub(r"(?i)\b(Cre|Iot|Hvac|Ui|Ux|Ai|Ml)\b", lambda m: m.group(0).upper(), titled)
    return titled
