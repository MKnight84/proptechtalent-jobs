/* Shared display cleanup for titles and locations. Loaded before app.js. */
(function (root) {
  const COUNTRY = {
    US: "United States", USA: "United States", UK: "United Kingdom", GB: "United Kingdom",
    THA: "Thailand", TH: "Thailand", BRA: "Brazil", BR: "Brazil", IND: "India", IN: "India",
    ARE: "United Arab Emirates", AE: "United Arab Emirates", NLD: "Netherlands", NL: "Netherlands",
    ROU: "Romania", RO: "Romania", CAN: "Canada", CA: "Canada", AUS: "Australia", AU: "Australia",
    DEU: "Germany", DE: "Germany", FRA: "France", FR: "France", ESP: "Spain", ES: "Spain",
    ITA: "Italy", IT: "Italy", MEX: "Mexico", MX: "Mexico", SGP: "Singapore", SG: "Singapore",
    JPN: "Japan", JP: "Japan", KOR: "South Korea", KR: "South Korea", ISR: "Israel", IL: "Israel",
    IRL: "Ireland", IE: "Ireland", POL: "Poland", PL: "Poland", CZE: "Czechia", CZ: "Czechia",
    CHE: "Switzerland", CH: "Switzerland", AUT: "Austria", AT: "Austria", BEL: "Belgium", BE: "Belgium",
    PRT: "Portugal", PT: "Portugal", SWE: "Sweden", SE: "Sweden", NOR: "Norway", NO: "Norway",
    DNK: "Denmark", DK: "Denmark", FIN: "Finland", FI: "Finland", NZL: "New Zealand", NZ: "New Zealand",
    ZAF: "South Africa", ZA: "South Africa", PHL: "Philippines", PH: "Philippines",
    COL: "Colombia", CO: "Colombia", ARG: "Argentina", AR: "Argentina", CHL: "Chile", CL: "Chile",
    TUR: "Turkey", TR: "Turkey", GRC: "Greece", GR: "Greece", HUN: "Hungary", HU: "Hungary",
    IDN: "Indonesia", ID: "Indonesia", MYS: "Malaysia", MY: "Malaysia", VNM: "Vietnam", VN: "Vietnam",
    TWN: "Taiwan", TW: "Taiwan", HKG: "Hong Kong", HK: "Hong Kong",
  };

  const US_STATES = {
    AL: 1, AK: 1, AZ: 1, AR: 1, CA: 1, CO: 1, CT: 1, DE: 1, FL: 1, GA: 1, HI: 1, ID: 1, IL: 1, IN: 1, IA: 1,
    KS: 1, KY: 1, LA: 1, ME: 1, MD: 1, MA: 1, MI: 1, MN: 1, MS: 1, MO: 1, MT: 1, NE: 1, NV: 1, NH: 1, NJ: 1,
    NM: 1, NY: 1, NC: 1, ND: 1, OH: 1, OK: 1, OR: 1, PA: 1, RI: 1, SC: 1, SD: 1, TN: 1, TX: 1, UT: 1, VT: 1,
    VA: 1, WA: 1, WV: 1, WI: 1, WY: 1, DC: 1,
  };

  function cleanTitle(title) {
    return String(title || "").replace(/^\s*\*+\s*/, "").trim();
  }

  function isRemote(text) {
    return /^remote([\s-].*)?$/i.test(String(text || "").trim());
  }

  function looksLikeStreet(part) {
    return /\d/.test(part) || /\b(street|st\.|avenue|ave\.|road|rd\.|drive|dr\.|blvd|boulevard|lane|ln\.|way|court|ct\.|floor|bldg|building|suite|plot|park|moo|level|block|wtc)\b/i.test(part);
  }

  function looksLikeCity(part) {
    if (!part || isRemote(part) || looksLikeStreet(part)) return false;
    if (/^(client site|headquarters|hq)$/i.test(part)) return false;
    if (/^[A-Z]{2,3}$/.test(part) && (COUNTRY[part] || US_STATES[part])) return false;
    return /[A-Za-z]/.test(part);
  }

  function countryName(codeOrName) {
    const key = String(codeOrName || "").trim().toUpperCase();
    if (COUNTRY[key]) return COUNTRY[key];
    if (/united states|usa|u\.s\./i.test(codeOrName)) return "United States";
    if (/united kingdom|great britain/i.test(codeOrName)) return "United Kingdom";
    return String(codeOrName || "").trim();
  }

  const METRO_CANON = {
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
    "sf": "San Francisco, United States",
    "los angeles": "Los Angeles, United States",
    "los angeles, ca": "Los Angeles, United States",
    "los angeles, california, united states": "Los Angeles, United States",
    "chicago": "Chicago, United States",
    "chicago, il": "Chicago, United States",
    "chicago, illinois, united states": "Chicago, United States",
    "austin": "Austin, United States",
    "austin, tx": "Austin, United States",
    "austin, texas, united states": "Austin, United States",
    "boston": "Boston, United States",
    "boston, ma": "Boston, United States",
    "boston, massachusetts, united states": "Boston, United States",
    "seattle": "Seattle, United States",
    "seattle, wa": "Seattle, United States",
    "seattle, washington, united states": "Seattle, United States",
    "denver": "Denver, United States",
    "denver, co": "Denver, United States",
    "london": "London, United Kingdom",
    "london, uk": "London, United Kingdom",
    "london, united kingdom": "London, United Kingdom",
    "toronto": "Toronto, Canada",
    "toronto, on": "Toronto, Canada",
    "toronto, ontario, canada": "Toronto, Canada",
  };

  // Flat tags stay on the job; parents roll up subtypes for filtering.
  const SECTOR_PARENT = {
    "residential technology": "Residential",
    "apartment": "Residential",
    "construction (hardware)": "Construction Technology",
    "construction (software)": "Construction Technology",
    "cre technology": "CRE Technology",
    "office": "Office",
    "hotel": "Hospitality",
    "industrial": "Industrial",
    "retail": "Retail",
  };

  function canonicalizeMetro(label) {
    const key = String(label || "").trim().toLowerCase().replace(/\s+/g, " ");
    if (!key) return "";
    if (METRO_CANON[key]) return METRO_CANON[key];
    // Strip trailing HQ / hybrid notes for another pass.
    const stripped = key.replace(/\s*\(.*?\)\s*/g, "").replace(/\s+hq$/i, "").trim();
    if (METRO_CANON[stripped]) return METRO_CANON[stripped];
    return label;
  }

  function sectorParent(label) {
    const n = normalizeSector(label);
    if (!n) return "";
    return SECTOR_PARENT[n.toLowerCase()] || "";
  }

  function sectorMatches(jobSectorLabels, filterLabel) {
    const want = normalizeSector(filterLabel).toLowerCase();
    if (!want) return false;
    for (const raw of jobSectorLabels || []) {
      const n = normalizeSector(raw);
      if (!n) continue;
      const key = n.toLowerCase();
      if (key === want) return true;
      if (sectorParent(n).toLowerCase() === want) return true;
      if (key.startsWith(want + " ")) return true;
    }
    return false;
  }

  function cleanLocation(raw) {
    const text = String(raw || "").trim();
    if (!text) return "";
    if (isRemote(text) || /^remote-/i.test(text)) return "Remote";

    if (text.includes("|")) {
      const parts = text.split("|").map((p) => p.trim()).filter(Boolean);
      let country = "";
      let city = "";
      if (parts[0] && (COUNTRY[parts[0].toUpperCase()] || /^[A-Z]{2,3}$/.test(parts[0]))) {
        country = countryName(parts[0]);
      }
      for (let i = 1; i < parts.length; i++) {
        const p = parts[i];
        if (US_STATES[p.toUpperCase()] && country === "United States") continue;
        if (looksLikeCity(p)) { city = p.replace(/\s*\(.*?\)\s*/g, "").trim(); break; }
      }
      if (!city) {
        for (let i = parts.length - 1; i >= 0; i--) {
          if (looksLikeCity(parts[i])) { city = parts[i].replace(/\s*\(.*?\)\s*/g, "").trim(); break; }
        }
      }
      if (city && country) return canonicalizeMetro(city + ", " + country);
      if (city) return canonicalizeMetro(city);
      if (country) return country;
      return parts.filter((p) => !looksLikeStreet(p)).slice(0, 2).join(", ") || text;
    }

    // bare country codes / names
    if (COUNTRY[text.toUpperCase()] || /^(united states|usa|u\.s\.|united kingdom)$/i.test(text)) {
      return countryName(text);
    }

    // "City, ST, Country" / "City, Country" / "City, ST (Headquarters)"
    let cleaned = text.replace(/\s*\(.*?\)\s*/g, "").trim();
    if (isRemote(cleaned)) return "Remote";
    const bits = cleaned.split(",").map((p) => p.trim()).filter(Boolean);
    if (bits.length >= 2) {
      const city = bits[0];
      let country = bits[bits.length - 1];
      if (bits.length >= 3 && US_STATES[bits[1].toUpperCase()]) country = "United States";
      else if (US_STATES[country.toUpperCase()]) country = "United States";
      else country = countryName(country);
      if (looksLikeCity(city)) return canonicalizeMetro(city + ", " + country);
    }
    return canonicalizeMetro(cleaned);
  }

  function cleanLocations(list) {
    const out = [];
    const seen = new Set();
    for (const raw of list || []) {
      const cleaned = cleanLocation(raw);
      if (!cleaned) continue;
      const key = cleaned.toLowerCase();
      if (seen.has(key)) continue;
      seen.add(key);
      out.push(cleaned);
    }
    return out;
  }

  function normalizeSector(label) {
    const raw = String(label || "").trim();
    if (!raw || /^all types$/i.test(raw)) return "";
    return raw.replace(/\w\S*/g, (w) => w.charAt(0).toUpperCase() + w.slice(1).toLowerCase())
      .replace(/\b(And|Or|Of|The)\b/g, (w) => w.toLowerCase())
      .replace(/\b(Cre|Iot|Hvac|Ui|Ux|Ai|Ml)\b/gi, (w) => w.toUpperCase());
  }

  root.DisplayClean = {
    cleanTitle, cleanLocation, cleanLocations, normalizeSector, isRemote,
    canonicalizeMetro, sectorParent, sectorMatches, METRO_CANON, SECTOR_PARENT,
  };
})(typeof window !== "undefined" ? window : globalThis);
