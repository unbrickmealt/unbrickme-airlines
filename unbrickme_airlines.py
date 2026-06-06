import math
import streamlit as st
import folium
from streamlit_folium import st_folium
import airportsdata

AVGAS_WEIGHT_LB_PER_GAL = 6.0
RESERVE_HOURS = 1.0
HOME_AIRPORT = "KSNA"

AIRCRAFT = {
    "Cessna 172": {"max_passengers": 3, "useful_load": 850, "fuel_capacity": 53, "fuel_burn": 9, "cruise_speed": 120, "hourly_rate": 180},
    "Cessna 182": {"max_passengers": 3, "useful_load": 1100, "fuel_capacity": 88, "fuel_burn": 14, "cruise_speed": 140, "hourly_rate": 260},
    "Cessna 206": {"max_passengers": 5, "useful_load": 1500, "fuel_capacity": 92, "fuel_burn": 16, "cruise_speed": 145, "hourly_rate": 350},
    "Beechcraft Bonanza": {"max_passengers": 5, "useful_load": 1100, "fuel_capacity": 74, "fuel_burn": 15, "cruise_speed": 165, "hourly_rate": 400},
    "Piper Malibu": {"max_passengers": 5, "useful_load": 1300, "fuel_capacity": 120, "fuel_burn": 20, "cruise_speed": 210, "hourly_rate": 650},
}

@st.cache_data
def load_airports():
    airports = airportsdata.load("ICAO")
    options = []

    for code, a in airports.items():
        lat = a.get("lat")
        lon = a.get("lon")
        if lat is None or lon is None:
            continue

        icao = a.get("icao", code)
        iata = a.get("iata", "")
        name = a.get("name", "Unknown airport")
        city = a.get("city", "")
        country = a.get("country", "")

        label = f"{icao}"
        if iata:
            label += f" / {iata}"
        label += f" — {name}"
        if city:
            label += f" — {city}"
        if country:
            label += f", {country}"

        options.append({
            "label": label,
            "icao": icao,
            "iata": iata,
            "name": name,
            "lat": lat,
            "lon": lon,
        })

    return sorted(options, key=lambda x: x["label"])


AIRPORT_OPTIONS = load_airports()
AIRPORT_LABELS = [a["label"] for a in AIRPORT_OPTIONS]
AIRPORT_BY_LABEL = {a["label"]: a for a in AIRPORT_OPTIONS}


def find_airport_by_icao(code):
    for a in AIRPORT_OPTIONS:
        if a["icao"] == code.upper():
            return a
    return None


def haversine_nm(lat1, lon1, lat2, lon2):
    radius_nm = 3440.065

    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    d_phi = math.radians(lat2 - lat1)
    d_lambda = math.radians(lon2 - lon1)

    aa = (
        math.sin(d_phi / 2) ** 2
        + math.cos(phi1) * math.cos(phi2) * math.sin(d_lambda / 2) ** 2
    )

    c = 2 * math.atan2(math.sqrt(aa), math.sqrt(1 - aa))
    return radius_nm * c


def calculate_payload_range(aircraft, passenger_weights, luggage_weight):
    payload = sum(passenger_weights) + luggage_weight
    remaining_for_fuel_lb = aircraft["useful_load"] - payload

    max_fuel_gal = max(
        0,
        min(
            aircraft["fuel_capacity"],
            remaining_for_fuel_lb / AVGAS_WEIGHT_LB_PER_GAL,
        ),
    )

    reserve_fuel_gal = aircraft["fuel_burn"] * RESERVE_HOURS
    trip_fuel_gal = max(0, max_fuel_gal - reserve_fuel_gal)

    endurance_hr = trip_fuel_gal / aircraft["fuel_burn"]
    range_nm = endurance_hr * aircraft["cruise_speed"]

    return payload, max_fuel_gal, endurance_hr, range_nm


def make_map(center, range_nm, departure=None, destination=None):
    m = folium.Map(
        location=[center["lat"], center["lon"]],
        zoom_start=6,
        tiles="OpenStreetMap",
    )

    folium.Marker(
        [center["lat"], center["lon"]],
        popup=f"{center['icao']} / {center['iata']}<br>{center['name']}",
        tooltip="Range ring center",
    ).add_to(m)

    folium.Circle(
        location=[center["lat"], center["lon"]],
        radius=range_nm * 1852,
        popup=f"Estimated range: {range_nm:.0f} nm",
        fill=True,
        fill_opacity=0.12,
    ).add_to(m)

    if departure:
        folium.Marker(
            [departure["lat"], departure["lon"]],
            popup=f"{departure['icao']} / {departure['iata']}<br>{departure['name']}",
            tooltip="Departure",
        ).add_to(m)

    if destination:
        folium.Marker(
            [destination["lat"], destination["lon"]],
            popup=f"{destination['icao']} / {destination['iata']}<br>{destination['name']}",
            tooltip="Destination",
        ).add_to(m)

    if departure and destination:
        folium.PolyLine(
            [
                [departure["lat"], departure["lon"]],
                [destination["lat"], destination["lon"]],
            ],
            tooltip="Direct route",
        ).add_to(m)

    return m


def get_selected_airport(label):
    if label is None:
        return None
    return AIRPORT_BY_LABEL.get(label)


st.set_page_config(
    page_title="Unbrickme Airlines",
    page_icon="✈️",
    layout="wide",
)

if "range_center_label" not in st.session_state:
    st.session_state.range_center_label = None

if "departure_label_saved" not in st.session_state:
    st.session_state.departure_label_saved = None

if "destination_label_saved" not in st.session_state:
    st.session_state.destination_label_saved = None


st.title("✈️ Unbrickme Airlines Ticket Simulator")
st.caption("Fictional private travel simulator. Not an airline. Not charter. Just vibes.")

st.markdown("""
### Why fly Unbrickme Airlines?
- FBOs instead of terminals
- No TSA line simulator
- Smaller airports
- Direct flights when range allows
- Fuel stops available when your dreams exceed your tanks
""")

aircraft_name = st.selectbox("Choose your aircraft", list(AIRCRAFT.keys()))
selected_aircraft = AIRCRAFT[aircraft_name]

st.info(
    f"{aircraft_name} allows up to **{selected_aircraft['max_passengers']} passenger(s)** "
    "because one seat is reserved for the pilot."
)

party_size = st.number_input(
    "How many people are in your party?",
    min_value=1,
    max_value=selected_aircraft["max_passengers"],
    value=min(2, selected_aircraft["max_passengers"]),
    step=1,
)

passenger_weights = []

for i in range(int(party_size)):
    passenger_weights.append(
        st.number_input(
            f"Passenger {i + 1} weight, lb",
            min_value=0.0,
            value=170.0,
            step=1.0,
        )
    )

luggage_weight = st.number_input(
    "Total luggage weight, lb",
    min_value=0.0,
    value=50.0,
    step=1.0,
)

payload, max_fuel_gal, endurance_hr, range_nm = calculate_payload_range(
    selected_aircraft,
    passenger_weights,
    luggage_weight,
)

st.divider()

c1, c2, c3, c4 = st.columns(4)
c1.metric("Payload", f"{payload:.0f} lb")
c2.metric("Max fuel", f"{max_fuel_gal:.1f} gal")
c3.metric("Trip endurance", f"{endurance_hr:.1f} hr")
c4.metric("Estimated range", f"{range_nm:.0f} nm")

if payload > selected_aircraft["useful_load"]:
    st.error("Payload exceeds useful load. This aircraft cannot carry this load in the simulation.")
elif range_nm <= 0:
    st.warning("Little or no usable trip fuel after reserve.")
else:
    st.success("Use the range ring to gauge nonstop capability before selecting airports.")

st.subheader("🗺️ Range Map")

home_airport = find_airport_by_icao(HOME_AIRPORT)

range_center = (
    get_selected_airport(st.session_state.range_center_label)
    if st.session_state.range_center_label
    else home_airport
)

departure_saved = get_selected_airport(st.session_state.departure_label_saved)
destination_saved = get_selected_airport(st.session_state.destination_label_saved)

main_map = make_map(
    range_center,
    range_nm,
    departure_saved,
    destination_saved,
)

st_folium(main_map, width=1100, height=600)

with st.form("range_center_form"):
    range_center_label_input = st.selectbox(
        "Center range ring at",
        AIRPORT_LABELS,
        index=None,
        placeholder="Type an airport to change it...",
    )

    update_range_center = st.form_submit_button("Update range center")

if update_range_center and range_center_label_input is not None:
    st.session_state.range_center_label = range_center_label_input
    st.rerun()

st.caption(
    f"Current range ring center: **{range_center['icao']} / {range_center['iata']} — {range_center['name']}**"
)

st.divider()
st.subheader("🛫 Select Your Route")

st.info(
    "Aircraft home base: **KSNA / SNA — John Wayne / Orange County**. "
    "If departure is not KSNA, a repositioning fee applies based on distance from KSNA."
)

with st.form("route_form"):
    departure_label_input = st.selectbox(
        "Departure airport",
        AIRPORT_LABELS,
        index=None,
        placeholder="Start typing an airport...",
    )

    destination_label_input = st.selectbox(
        "Destination airport",
        AIRPORT_LABELS,
        index=None,
        placeholder="Start typing an airport...",
    )

    update_route = st.form_submit_button("Update route")

if update_route:
    if departure_label_input is not None:
        st.session_state.departure_label_saved = departure_label_input

    if destination_label_input is not None:
        st.session_state.destination_label_saved = destination_label_input

    st.rerun()

departure = get_selected_airport(st.session_state.departure_label_saved)
destination = get_selected_airport(st.session_state.destination_label_saved)

if departure is None or destination is None:
    st.warning("Select a departure and destination airport, then click Update route.")
    st.caption("Disclaimer: Fictional simulator only. Not a real quote, airline, broker, charter operator, or flight planning tool.")
    st.stop()

distance_nm = haversine_nm(
    departure["lat"],
    departure["lon"],
    destination["lat"],
    destination["lon"],
)

flight_hours = distance_nm / selected_aircraft["cruise_speed"]
aircraft_cost = flight_hours * selected_aircraft["hourly_rate"]
ramp_fees = 100

reposition_distance_nm = 0
reposition_fee = 0

if departure["icao"] != HOME_AIRPORT:
    reposition_distance_nm = haversine_nm(
        home_airport["lat"],
        home_airport["lon"],
        departure["lat"],
        departure["lon"],
    )
    reposition_fee = 500 + reposition_distance_nm * 3

total_cost = aircraft_cost + ramp_fees + reposition_fee

range_status = "Nonstop possible in this simulation."
if distance_nm > range_nm:
    range_status = "Fuel stop required."

st.divider()
st.subheader("🎟️ Simulated Ticket")

st.write(f"**Aircraft:** {aircraft_name}")
st.write(f"**Route:** {departure['icao']} → {destination['icao']}")
st.write(f"**Passengers:** {party_size}")
st.write(f"**Luggage:** {luggage_weight:.0f} lb")
st.write(f"**Distance:** {distance_nm:.0f} nm")
st.write(f"**Estimated flight time:** {flight_hours:.1f} hr")
st.write(f"**Range status:** {range_status}")

st.write("### Estimated Cost")
st.write(f"Aircraft time: **${aircraft_cost:,.0f}**")
st.write(f"Ramp / FBO fees: **${ramp_fees:,.0f}**")

if departure["icao"] != HOME_AIRPORT:
    st.write(f"Repositioning distance KSNA → {departure['icao']}: **{reposition_distance_nm:.0f} nm**")
    st.write(f"Repositioning fee: **${reposition_fee:,.0f}**")
else:
    st.write("Repositioning fee: **$0** — aircraft already based at KSNA")

st.write(f"### Total simulated cost: **${total_cost:,.0f}**")

if aircraft_name == "Piper Malibu":
    st.info("Piper Malibu selected: pressurization vibes enabled. Mini-airliner mode.")
else:
    st.info("Non-pressurized piston selected: still private, still awesome.")

st.caption("Disclaimer: Fictional simulator only. Not a real quote, airline, broker, charter operator, or flight planning tool.")