"""
Regions the world dataset replaced: ``{old id: id of the region that is there now}``.

An import moves marks and locations to the new region, and restoring an older backup finds it too.

When ``COUNTRY_REGION_JSON_VERSION`` changes, add every region the new version dropped. For one that
was split, name the part with its capital or most of its cities: a location that has a city goes
where the city went. A dropped region that is missing here stays for the people who use it, and the
import names it.
"""

REPLACED_REGIONS = {
    'AO-CCU': 'AO-CBG',  # Cuando Cubango, split into Cubango and Cuando
    'BL-00': 'BL-01',  # Saint-Barthélemy
    'EE-251': 'EE-250',  # Jõhvi
    'EE-803': 'EE-250',  # Toila, merged into Jõhvi
    'ET-SN': 'ET-56',  # Southern Nations, split into South and Central Ethiopia
    'GF-00': 'GF-01',  # French Guiana
    'GR-13': 'GR-G',  # Achaea, part of West Greece
    'IT-SU': 'IT-CI',  # South Sardinia, split into Sulcis Iglesiente, Medio Campidano and Cagliari
    'KR-29': 'KR-12',  # Gwangju, merged with South Jeolla
    'KR-46': 'KR-12',  # South Jeolla, merged with Gwangju
    'LU-G': 'LU-GR',  # Grevenmacher
    'LU-L': 'LU-LU',  # Luxembourg
    'LV-102': 'LV-059',  # Varakļāni, merged into Madona
    'MF-00': 'MF-01',  # Saint-Martin
    'PM-00': 'PM-01',  # Saint-Pierre and Miquelon
    'TF-00': 'TF-03',  # French Southern Territories, split into Kerguelen and four others
    'TT-ETO': 'TT-TOB',  # Eastern Tobago
    'TT-WTO': 'TT-TOB',  # Western Tobago
}
