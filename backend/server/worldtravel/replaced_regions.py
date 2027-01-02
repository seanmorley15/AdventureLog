"""
Regions the world dataset replaced: ``{old id: id of the region that is there now}``.

An import works most of them out by itself, by the name or by where the cities went. This list goes
first, for the ones it cannot (a merged or split region with no cities, or a mistake in the data), and
tells what a region in an older backup is called now.

After changing ``COUNTRY_REGION_JSON_VERSION``, add the regions the new version dropped. For one that was
split, name the part with its capital or most of its cities: a location that has a city goes where the
city went. A dropped region with no replacement stays for the people who use it, and the import names it.
Check regions that kept their code but got a new name: the import takes the name for the place.
"""

REPLACED_REGIONS = {
    'AO-CCU': 'AO-CBG',  # Cuando Cubango, split into Cubango and Cuando
    'BL-00': 'BL-01',  # Saint-Barthélemy
    'EE-251': 'EE-250',  # Jõhvi
    'EE-803': 'EE-250',  # Toila, merged into Jõhvi
    'ET-SN': 'ET-56',  # Southern Nations, split into South and Central Ethiopia
    'GF-00': 'GF-01',  # French Guiana
    'GR-13': 'GR-G',  # Achaea, part of West Greece
    'GR-22': 'GR-F',  # Corfu; the data files the towns of these three islands under Thessaly
    'GR-23': 'GR-F',  # Kefalonia
    'GR-24': 'GR-F',  # Lefkada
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
