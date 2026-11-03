"""Hand-picked places worth visiting, keyed by their English Wikipedia title.

"Top places" is a judgement call, so the shortlist is curated here and everything else
(summary, photo, coordinates, popularity) comes live from Wikipedia and Wikidata.
Add a place by appending a line; the title must match an English Wikipedia article.
"""

from app.places.models import PlaceCategory as C
from app.places.models import PlaceRegion as R

CATALOG: list[tuple[str, C, R]] = [
    # Dublin
    ("Book of Kells", C.museum, R.dublin),
    ("Trinity College Dublin", C.landmark, R.dublin),
    ("Guinness Storehouse", C.experience, R.dublin),
    ("Dublin Castle", C.history, R.dublin),
    ("Kilmainham Gaol", C.history, R.dublin),
    ("St Patrick's Cathedral, Dublin", C.history, R.dublin),
    ("Christ Church Cathedral, Dublin", C.history, R.dublin),
    ("General Post Office, Dublin", C.history, R.dublin),
    ("Glasnevin Cemetery", C.history, R.dublin),
    ("Malahide Castle", C.history, R.dublin),
    ("Chester Beatty Library", C.museum, R.dublin),
    ("National Gallery of Ireland", C.museum, R.dublin),
    ("National Museum of Ireland – Archaeology", C.museum, R.dublin),
    ("Irish Museum of Modern Art", C.museum, R.dublin),
    ("EPIC The Irish Emigration Museum", C.museum, R.dublin),
    ("Little Museum of Dublin", C.museum, R.dublin),
    ("Marsh's Library", C.museum, R.dublin),
    ("Phoenix Park", C.nature, R.dublin),
    ("St Stephen's Green", C.nature, R.dublin),
    ("National Botanic Gardens (Ireland)", C.nature, R.dublin),
    ("Howth Head", C.nature, R.dublin),
    ("Killiney Hill", C.nature, R.dublin),
    ("Temple Bar, Dublin", C.landmark, R.dublin),
    ("Ha'penny Bridge", C.landmark, R.dublin),
    ("Spire of Dublin", C.landmark, R.dublin),
    ("Grafton Street", C.landmark, R.dublin),
    ("Dublin Zoo", C.experience, R.dublin),
    ("Croke Park", C.experience, R.dublin),
    ("Old Jameson Distillery", C.experience, R.dublin),
    # Rest of Ireland
    ("Cliffs of Moher", C.nature, R.ireland),
    ("Ring of Kerry", C.nature, R.ireland),
    ("Killarney National Park", C.nature, R.ireland),
    ("Gap of Dunloe", C.nature, R.ireland),
    ("Connemara National Park", C.nature, R.ireland),
    ("Wicklow Mountains National Park", C.nature, R.ireland),
    ("The Burren", C.nature, R.ireland),
    ("Aran Islands", C.nature, R.ireland),
    ("Dingle Peninsula", C.nature, R.ireland),
    ("Slieve League", C.nature, R.ireland),
    ("Croagh Patrick", C.nature, R.ireland),
    ("Powerscourt Estate", C.nature, R.ireland),
    ("Skellig Michael", C.history, R.ireland),
    ("Brú na Bóinne", C.history, R.ireland),
    ("Glendalough", C.history, R.ireland),
    ("Rock of Cashel", C.history, R.ireland),
    ("Hill of Tara", C.history, R.ireland),
    ("Kylemore Abbey", C.history, R.ireland),
    ("Kilkenny Castle", C.history, R.ireland),
    ("Blarney Castle", C.history, R.ireland),
    ("Bunratty Castle", C.history, R.ireland),
    ("Muckross House", C.history, R.ireland),
    ("Spike Island, County Cork", C.history, R.ireland),
    ("English Market", C.experience, R.ireland),
    ("Fota Wildlife Park", C.experience, R.ireland),
]
