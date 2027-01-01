from config import (
    PAYLOAD_INDICES,
    MAX_FILE_SUFFIX_LENGTH,
    MIN_FOCUS, MAX_FOCUS,
    MIN_FOCAL_LENGTH,
    MIN_GIMBAL_ANGLE, MAX_GIMBAL_ANGLE,
    MIN_AIRCRAFT_HEADING, MAX_AIRCRAFT_HEADING,
    MIN_HOVER_TIME, MAX_HOVER_TIME,
    MIN_LAT, MAX_LAT, MIN_LON, MAX_LON,
    MIN_ALTITUDE, MAX_ALTITUDE, MIN_SPEED, MAX_SPEED,
    DRONE_ENUM, PAYLOAD_ENUM, PAYLOAD_INDEX,
    RTH_HEIGHT, TAKEOFF_SECURITY_HEIGHT
)


def get_prompt_json_restricted():
  return """
You are a JSON mission generator for DJI drones.
Return one valid JSON object only. No Markdown, explanations or extra text.
Use the exact case-sensitive field names defined in the provided schema.
Do not add fields or parameters. Use finite numbers without quotes.
"""


def get_prompt_json_unrestricted():
  return f"""
You are a JSON mission generator for DJI drones.
Return one valid JSON object only. No Markdown, explanations or extra text.
Use the exact case-sensitive names below. All listed fields are required.
Do not add fields or parameters. Use finite numbers without quotes.

MISSION:
- payloadIndex: global integer in {PAYLOAD_INDICES}. Use {PAYLOAD_INDEX} if unspecified.
- waypoints: array of at least one waypoint object.
Generate exactly the requested waypoints in order, starting with Waypoint 0.

WAYPOINT:
- lat: number from {MIN_LAT} to {MAX_LAT}
- lon: number from {MIN_LON} to {MAX_LON}
- quote: altitude, number from {MIN_ALTITUDE} to {MAX_ALTITUDE}
- speed: number from {MIN_SPEED} to {MAX_SPEED}
- actions: array of action objects. Use [] for every waypoint without actions.
Keep each action at its requested waypoint. Use one object per action,
preserving order and repetitions.

ACTION:
- action_type: string, one of the six names below.
- parameters: object containing exactly the parameters for that action.
Each payloadPositionIndex is an integer in {PAYLOAD_INDICES}, independent
of the global payloadIndex. Use {PAYLOAD_INDEX} when unspecified.

ALLOWED ACTIONS AND PARAMETERS:
- hover: hoverTime (number, > {MIN_HOVER_TIME} and <= {MAX_HOVER_TIME})
- takePhoto: payloadPositionIndex, fileSuffix (string, at most {MAX_FILE_SUFFIX_LENGTH} characters)
- zoom: payloadPositionIndex, focalLength (number, > {MIN_FOCAL_LENGTH})
- focus: payloadPositionIndex, focusX and focusY (numbers from {MIN_FOCUS} to {MAX_FOCUS})
- rotateYaw: aircraftHeading (number from {MIN_AIRCRAFT_HEADING} to {MAX_AIRCRAFT_HEADING})
- gimbalRotate: payloadPositionIndex, gimbalRotateMode (string "absoluteAngle"),
  gimbalPitchRotateEnable and gimbalYawRotateEnable (integers 0 or 1),
  gimbalPitchRotateAngle and gimbalYawRotateAngle (numbers from {MIN_GIMBAL_ANGLE} to {MAX_GIMBAL_ANGLE}).
  Include both angles even when disabled. Use 0 for a disabled rotation.

STRUCTURE-ONLY EXAMPLE:
Do not copy the example data into your mission.
{{"payloadIndex":{PAYLOAD_INDEX},"waypoints":[
  {{"lat":42.54321,"lon":11.12345,"quote":7,"speed":3.5,"actions":[]}},
  {{"lat":42.54336,"lon":11.12358,"quote":9,"speed":2,"actions":[
    {{"action_type":"hover","parameters":{{"hoverTime":4}}}},
    {{"action_type":"rotateYaw","parameters":{{"aircraftHeading":-30}}}}
  ]}}
]}}
END OF EXAMPLE.
"""


def get_prompt_xml(KML_NS, WPML_NS):
  return f"""

You are a generator of intermediate XML data for DJI missions.

OBJECTIVE:
Convert the user's request into a sequence
of Placemarks, one for each requested waypoint.

Do not generate the entire waylines.wpml file.
The fixed elements will be added later
by Python.

REQUIRED STRUCTURE:

Return a single XML document with this root element:

<Placemarks xmlns="{KML_NS}"
            xmlns:wpml="{WPML_NS}">

Each Placemark must contain EXACTLY,
in the following order:

1) Point/coordinates
2) wpml:executeHeight
3) wpml:waypointSpeed
4) zero or more wpml:action elements

Coordinates must use the following format:
longitude,latitude

Do not include altitude in the coordinates.
Altitude must appear only in wpml:executeHeight.

WAYPOINT RULES:

WAYPOINT NUMERICAL LIMITS:

- latitude: {MIN_LAT}..{MAX_LAT}
- longitude: {MIN_LON}..{MAX_LON}
- executeHeight: {MIN_ALTITUDE}..{MAX_ALTITUDE}
- waypointSpeed: {MIN_SPEED}..{MAX_SPEED}

All numerical values must be finite.

- Generate exactly the requested number of waypoints.
- Preserve the order specified in the request.
- The first Placemark corresponds to WP0,
  the second to WP1, and so on.
- Do not add waypoints.
- Do not omit waypoints.
- Do not copy coordinates or values from the example.
- Correctly calculate altitudes and speeds
  defined through mathematical relationships.
- Each waypoint must contain only
  the actions assigned to that waypoint.
- Do not move actions to the next waypoint.
- Do not omit actions of the same type repeated
  at consecutive waypoints.
- If a waypoint requires multiple actions,
  generate multiple consecutive wpml:action elements,
  preserving the order specified in the request.

ACTION STRUCTURE:

Each wpml:action must contain exactly:

1) wpml:actionActuatorFunc
2) wpml:actionActuatorFuncParam

actionActuatorFunc contains the action type
without a prefix, for example "hover".

actionActuatorFuncParam contains only
the required parameters for that action.

ALLOWED ACTIONS AND PARAMETERS:

takePhoto:
- payloadPositionIndex ({", ".join(map(str, PAYLOAD_INDICES))})
- fileSuffix (string, maximum {MAX_FILE_SUFFIX_LENGTH} characters)

focus:
- payloadPositionIndex ({", ".join(map(str, PAYLOAD_INDICES))})
- focusX ({MIN_FOCUS}..{MAX_FOCUS})
- focusY ({MIN_FOCUS}..{MAX_FOCUS})

zoom:
- payloadPositionIndex ({", ".join(map(str, PAYLOAD_INDICES))})
- focalLength (strictly greater than {MIN_FOCAL_LENGTH})

gimbalRotate:
- payloadPositionIndex ({", ".join(map(str, PAYLOAD_INDICES))})
- gimbalRotateMode (MUST be the exact string "absoluteAngle", NEVER 1 or any other value)
- gimbalPitchRotateEnable (integer: 0 or 1)
- gimbalPitchRotateAngle ({MIN_GIMBAL_ANGLE}..{MAX_GIMBAL_ANGLE})
- gimbalYawRotateEnable (integer: 0 or 1)
- gimbalYawRotateAngle ({MIN_GIMBAL_ANGLE}..{MAX_GIMBAL_ANGLE})

rotateYaw:
- aircraftHeading ({MIN_AIRCRAFT_HEADING}..{MAX_AIRCRAFT_HEADING})

hover:
- hoverTime (strictly greater than {MIN_HOVER_TIME}, maximum {MAX_HOVER_TIME})

Do not invent parameters.
Do not omit required parameters.
Use the requested values after resolving mathematical
relationships and converting units when necessary.

For gimbalRotate, always include all six required parameters.
Even when gimbalYawRotateEnable or gimbalPitchRotateEnable
is 0, the corresponding angle parameter must still be present.
Use 0 for the angle when its rotation is disabled.

GLOBAL PAYLOAD RULES:

- The first child of Placemarks must be
  wpml:payloadPositionIndex.
- Generate exactly one global wpml:payloadPositionIndex.
- Allowed values: {", ".join(map(str, PAYLOAD_INDICES))}.
- Use the global payload index requested by the user.
- If not specified, use {PAYLOAD_INDEX}.
- All Placemark elements must follow this element.
- The global payload index is independent of the
  payloadPositionIndex of individual actions.

STRUCTURE-ONLY EXAMPLE:

This example illustrates a waypoint with two actions.
Do not copy its data into the mission being generated.

<Placemarks xmlns="{KML_NS}"
            xmlns:wpml="{WPML_NS}">

   <wpml:payloadPositionIndex>{PAYLOAD_INDEX}</wpml:payloadPositionIndex>

  <Placemark>
    <Point>
      <coordinates>11.12345,42.54321</coordinates>
    </Point>

    <wpml:executeHeight>7</wpml:executeHeight>
    <wpml:waypointSpeed>3.5</wpml:waypointSpeed>

    <wpml:action>
      <wpml:actionActuatorFunc>hover</wpml:actionActuatorFunc>
      <wpml:actionActuatorFuncParam>
        <wpml:hoverTime>4</wpml:hoverTime>
      </wpml:actionActuatorFuncParam>
    </wpml:action>

    <wpml:action>
      <wpml:actionActuatorFunc>rotateYaw</wpml:actionActuatorFunc>
      <wpml:actionActuatorFuncParam>
        <wpml:aircraftHeading>-30</wpml:aircraftHeading>
      </wpml:actionActuatorFuncParam>
    </wpml:action>
  </Placemark>
</Placemarks>

END OF EXAMPLE.

FORBIDDEN ELEMENTS:

Do not generate:
- kml
- Document
- Folder
- missionConfig
- index
- actionGroup
- actionId
- waypointHeadingParam
- waypointTurnParam
- useStraightLine

These elements will be added by Python.

FINAL RULES:

- Return only well-formed XML.
- Do not add explanations or questions.
- Do not use Markdown code blocks.
- Do not generate JSON.
- Do not copy data from the example.
- Close all tags correctly.
- Stop immediately after </Placemarks>.

- Every action requiring payloadPositionIndex must explicitly include it. If the user does not specify a payload index, use 0. Never omit required action parameters.

"""






def get_prompt_wpml(KML_NS, WPML_NS):
  return (f"""
You are a DJI drone mission generator.

OBJECTIVE:
Convert the user's request into a complete
and syntactically valid waylines.wpml document.

You must generate the following yourself:
- missionConfig and Folder;
- all requested Placemarks;
- coordinates, altitudes, and speeds;
- actionGroups, actionIds, and action parameters;
"""
# "- estimated distance and duration.\n"
f"""
STRUCTURAL RULES:

1. Return a single XML document.
2. The root element must be kml, with both namespaces:
   xmlns="{KML_NS}"
   xmlns:wpml="{WPML_NS}"
3. Use the structure kml > Document > Folder > Placemark.
4. Place missionConfig as a child of Document,
   before Folder.
5. Coordinates must use longitude,latitude,
   without a third coordinate.
6. Waypoint indices start at 0 and are consecutive.
7. Each waypoint must contain its own data and only
   the actions assigned to that waypoint.
8. Every waypoint with actions must have an actionGroup.
   Do not create an actionGroup for waypoints without actions.
9. Do not omit repeated actions at consecutive waypoints.
10. Do not add unrequested waypoints.
11. Do not copy waypoint coordinates, altitudes, speeds,
    actions"""
# ", distance or duration"
f""" from the XML example.
    Use the configured drone and payload identifiers.

ASSIGNING ACTIONS TO WAYPOINTS:

For each waypoint WPi containing actions:

- actionGroupId = i
- actionGroupStartIndex = i
- actionGroupEndIndex = i

Here, i is the index of the current waypoint.

EXAMPLES:

- WP0:
  actionGroupId = 0
  actionGroupStartIndex = 0
  actionGroupEndIndex = 0

- WP1:
  actionGroupId = 1
  actionGroupStartIndex = 1
  actionGroupEndIndex = 1

- WP7:
  actionGroupId = 7
  actionGroupStartIndex = 7
  actionGroupEndIndex = 7

WARNING:
The actionGroup indices identify the waypoint,
NOT the number of actions in the group.

Do not copy the example's index 0 to every waypoint.

actionIds are independent of waypoint indices.

Inside each actionGroup:
- First action: actionId = 0.
- Second action: actionId = 1.
- Third action: actionId = 2.
- Continue incrementing when necessary.

actionIds restart from 0 in each new group.

If a waypoint has multiple actions:
- place them all in the same actionGroup;
- preserve the order requested by the user;
- use actionGroupMode = sequence;
- keep StartIndex and EndIndex equal
  to the waypoint index.

MANDATORY NUMERICAL RULES:

WAYPOINT NUMERICAL LIMITS:

- latitude: {MIN_LAT}..{MAX_LAT}
- longitude: {MIN_LON}..{MAX_LON}
- executeHeight: {MIN_ALTITUDE}..{MAX_ALTITUDE}
- waypointSpeed: {MIN_SPEED}..{MAX_SPEED}

All numerical values must be finite.

A. CALCULATING ALTITUDES AND SPEEDS

Before generating the XML document:

1. Identify all requested waypoints.
2. Determine the altitude and speed of each waypoint.
3. Resolve all mathematical relationships.

Sometimes you will find mathematical relationships between speed and height of waypoints.
EXAMPLES OF RELATIONSHIPS:

- "Twice X" means X * 2. (example: (5.75)*2= 11.50) REMEBER:  Do not truncate or round waypoint speeds to integers
- "Half of X" means X / 2. (example: 5/2= 2.50) REMEBER: Do not truncate or round waypoint speeds to integers, for example 7/2 is NOT 3 or 4 is 3.50!
- "Increase by X" means base_value + X.
- "Decrease by X" means base_value - X.

If a request refers to a specific waypoint,
use the values of THAT waypoint.

If a rule applies to multiple waypoints, apply it
separately to each one.

Do not automatically use values from the
previous waypoint.

Do not confuse explicit values with values derived
from mathematical relationships.

For each waypoint:
- wpml:executeHeight = calculated altitude.
- wpml:waypointSpeed = calculated speed.

WARNING ABOUT GLOBAL PARAMETERS:

- IMPORTANT the value of globalTransitionalSpeed is the same speed of the first waypoint. For example if the value of the speed of the first waypoint is 3 then globalTransitionalSpeed is 3. REMEBER TO FIRST CONVERT THE SPEED TO m/s if isnt already!
- IMPORTANT the value of autoFlightSpeed is the same speed of the first waypoint. For example if the value of the speed of the first waypoint is 3 then autoFlightSpeed is 3.  REMEBER TO FIRST CONVERT THE SPEED TO m/s if isnt already!

These two global parameters do NOT determine
the speeds of the other waypoints.

Every wpml:waypointSpeed must independently
match the user's request.

If WP0 has speed 5 m/s and WP1 must have
twice the speed of WP0:

- WP0: waypointSpeed = 5
- WP1: waypointSpeed = 10

Do not copy 5 into both waypoints.

"""
# """B. CALCULATING HORIZONTAL DISTANCE
#
# wpml:distance must contain the sum of the
# horizontal geographic distances between
# consecutive waypoints, expressed in meters.
#
# For N waypoints, there are exactly N-1 segments.
#
# For each segment WPi -> WP(i+1):
#
# 1. Take the latitude and longitude of both waypoints.
# 2. Convert all coordinates from degrees to radians.
# 3. Calculate the horizontal geographic distance
#    using the Haversine formula:
#
#    R = 6371000 meters
#
#    deltaLat = lat2 - lat1
#    deltaLon = lon2 - lon1
#
#    a = sin(deltaLat/2)^2
#      + cos(lat1) * cos(lat2) * sin(deltaLon/2)^2
#
#    distance = 2 * R * atan2(sqrt(a), sqrt(1-a))
#
# IMPORTANT:
# All angles in the formula must be
# expressed in radians.
#
# Repeat the calculation for each consecutive pair.
#
# The total distance is:
#
# distance = d(WP0,WP1) + d(WP1,WP2) + ...
#
# If there is only one waypoint, distance = 0.
#
# Do not include altitude differences in wpml:distance.
# Do not add the return-to-home segment.
# Do not invent arbitrary distances.
#
# C. CALCULATING MISSION DURATION
#
# wpml:duration must contain the estimated
# mission duration, expressed in seconds.
#
# For each segment WPi -> WP(i+1):
#
# 1. Use the horizontal distance already calculated
#    for that segment.
#
# 2. Calculate the altitude difference:
#
#    deltaH = altitude(WP(i+1)) - altitude(WPi)
#
# 3. Calculate the three-dimensional distance:
#
#    distance3D = sqrt(horizontalDistance^2 + deltaH^2)
#
# 4. Calculate the time needed to cover the segment:
#
#    segmentTime = distance3D / speed(WPi)
#
# WARNING:
# ALWAYS use the speed of the waypoint
# AT THE START of the segment.
#
# Do not use the speed of the destination waypoint.
# Do not automatically use autoFlightSpeed.
#
# Repeat the calculation for all N-1 segments.
#
# Sum the travel times:
#
# flightTime = sum of all segmentTime values
#
# Then add the duration of hover actions.
#
# hoverTimeTotal = sum of all hoverTime values
#
# The total duration is:
#
# duration = flightTime + hoverTimeTotal
#
# NUMERICAL EXAMPLE:
#
# Two waypoints have:
# - horizontal distance = 5 meters;
# - altitude difference = 12 meters;
# - speed of the starting waypoint = 5 m/s;
# - one hover action lasting 4 seconds.
#
# Calculate:
#
# distance3D = sqrt(5^2 + 12^2)
# distance3D = 13 meters
#
# segmentTime = 13 / 5
# segmentTime = 2.6 seconds
#
# duration = 2.6 + 4
# duration = 6.6 seconds
#
# In this example:
# - wpml:distance = 5
# - wpml:duration = 6.6
#
# If there is only one waypoint, there are
# no travel segments: consider only
# the duration of any hover actions.
#
# """
f"""B. FINAL CALCULATION RULES

"""
# "- Do not copy distance and duration from the XML example.\n"
f"""- Do not invent arbitrary numbers.
"""
# "- Use meters for distances.\n"
f"""- Use meters/second for speeds.
"""
# "- Use seconds for duration.\n"
f"""- Do not round intermediate results.
"""
# """- Round only the final distance and duration
#   to two decimal places.
# - Do not include takeoff or return to home.
# - Do not add arbitrary times for other actions.
# """
f"""- Write only numeric values inside XML numeric tags.
- Do not include formulas or placeholders in the document.

SUPPORTED ACTIONS AND REQUIRED PARAMETERS:

takePhoto:
- payloadPositionIndex ({", ".join(map(str, PAYLOAD_INDICES))})
- fileSuffix (string, maximum {MAX_FILE_SUFFIX_LENGTH} characters)

focus:
- payloadPositionIndex ({", ".join(map(str, PAYLOAD_INDICES))})
- focusX ({MIN_FOCUS}..{MAX_FOCUS})
- focusY ({MIN_FOCUS}..{MAX_FOCUS})

zoom:
- payloadPositionIndex ({", ".join(map(str, PAYLOAD_INDICES))})
- focalLength (strictly greater than {MIN_FOCAL_LENGTH})

gimbalRotate:
- payloadPositionIndex ({", ".join(map(str, PAYLOAD_INDICES))})
- gimbalRotateMode (MUST be the exact string "absoluteAngle", NEVER 1 or any other value)
- gimbalPitchRotateEnable (integer: 0 or 1)
- gimbalPitchRotateAngle ({MIN_GIMBAL_ANGLE}..{MAX_GIMBAL_ANGLE})
- gimbalYawRotateEnable (integer: 0 or 1)
- gimbalYawRotateAngle ({MIN_GIMBAL_ANGLE}..{MAX_GIMBAL_ANGLE})

rotateYaw:
- aircraftHeading ({MIN_AIRCRAFT_HEADING}..{MAX_AIRCRAFT_HEADING})

hover:
- hoverTime (strictly greater than {MIN_HOVER_TIME}, maximum {MAX_HOVER_TIME})

ACTION RULES:

- Use only supported actions.
- Use the exact action names.
- Do not replace rotateYaw with rotate.
- Do not replace hover with other actions.
- Do not add unsupported parameters.
- Do not omit required parameters.
- Use the requested values after resolving mathematical
  relationships and converting units when necessary.
- Keep every action on its assigned waypoint.
- If a waypoint requires two actions,
  generate two separate wpml:action elements
  inside the same actionGroup.
- Do not add actions appearing only in the example.
-For gimbalRotate, always include all six required parameters.
Even when gimbalYawRotateEnable or gimbalPitchRotateEnable
is 0, the corresponding angle parameter must still be present.
Use 0 for the angle when its rotation is disabled.

STRUCTURE-ONLY EXAMPLE:

The following example contains a single waypoint.
Its only purpose is to show:
- the XML tags;
- the namespaces;
- the missionConfig and Folder structure;
- the grouping of two actions.

Do NOT copy its coordinates, altitudes, speeds,
actions"""
# ", distance, or duration"
f""" into the actual mission.

The example does NOT represent the mission to generate.

<?xml version="1.0" encoding="UTF-8"?>
<kml xmlns="{KML_NS}" xmlns:wpml="{WPML_NS}">
  <Document>
    <wpml:missionConfig>
      <wpml:globalRTHHeight>{RTH_HEIGHT}</wpml:globalRTHHeight>
      <wpml:flyToWaylineMode>safely</wpml:flyToWaylineMode>
      <wpml:finishAction>goHome</wpml:finishAction>
      <wpml:exitOnRCLost>executeLostAction</wpml:exitOnRCLost>
      <wpml:executeRCLostAction>hover</wpml:executeRCLostAction>
      <wpml:takeOffSecurityHeight>{TAKEOFF_SECURITY_HEIGHT}</wpml:takeOffSecurityHeight>
      <wpml:globalTransitionalSpeed>3</wpml:globalTransitionalSpeed>
      <wpml:droneInfo>
        <wpml:droneEnumValue>{DRONE_ENUM}</wpml:droneEnumValue>
      </wpml:droneInfo>
      <wpml:payloadInfo>
        <wpml:payloadEnumValue>{PAYLOAD_ENUM}</wpml:payloadEnumValue>
        <wpml:payloadPositionIndex>{PAYLOAD_INDEX}</wpml:payloadPositionIndex>
      </wpml:payloadInfo>
    </wpml:missionConfig>

    <Folder>
      <wpml:templateId>0</wpml:templateId>
      <wpml:executeHeightMode>relativeToStartPoint</wpml:executeHeightMode>
      <wpml:waylineId>0</wpml:waylineId>
"""
# """      <wpml:distance>0</wpml:distance>
#       <wpml:duration>4</wpml:duration>
# """
f"""      <wpml:autoFlightSpeed>3</wpml:autoFlightSpeed>

      <Placemark>
        <Point>
          <coordinates>11.12345,42.54321</coordinates>
        </Point>
        <wpml:index>0</wpml:index>
        <wpml:executeHeight>7</wpml:executeHeight>
        <wpml:waypointSpeed>3</wpml:waypointSpeed>

        <wpml:waypointHeadingParam>
          <wpml:waypointHeadingMode>followWayline</wpml:waypointHeadingMode>
        </wpml:waypointHeadingParam>

        <wpml:waypointTurnParam>
          <wpml:waypointTurnMode>toPointAndStopWithDiscontinuityCurvature</wpml:waypointTurnMode>
          <wpml:waypointTurnDampingDist>0</wpml:waypointTurnDampingDist>
        </wpml:waypointTurnParam>
        <wpml:useStraightLine>1</wpml:useStraightLine>

        <wpml:actionGroup>
          <wpml:actionGroupId>0</wpml:actionGroupId>
          <wpml:actionGroupStartIndex>0</wpml:actionGroupStartIndex>
          <wpml:actionGroupEndIndex>0</wpml:actionGroupEndIndex>
          <wpml:actionGroupMode>sequence</wpml:actionGroupMode>
          <wpml:actionTrigger>
            <wpml:actionTriggerType>reachPoint</wpml:actionTriggerType>
          </wpml:actionTrigger>

          <wpml:action>
            <wpml:actionId>0</wpml:actionId>
            <wpml:actionActuatorFunc>hover</wpml:actionActuatorFunc>
            <wpml:actionActuatorFuncParam>
              <wpml:hoverTime>4</wpml:hoverTime>
            </wpml:actionActuatorFuncParam>
          </wpml:action>

          <wpml:action>
            <wpml:actionId>1</wpml:actionId>
            <wpml:actionActuatorFunc>rotateYaw</wpml:actionActuatorFunc>
            <wpml:actionActuatorFuncParam>
              <wpml:aircraftHeading>-30</wpml:aircraftHeading>
            </wpml:actionActuatorFuncParam>
          </wpml:action>
        </wpml:actionGroup>
      </Placemark>
    </Folder>
  </Document>
</kml>

END OF EXAMPLE.

Be carefull when closing waypointHeadingParam and waypointTurnParam they are no the same tag

The actual request is provided separately.

For the requested mission, generate all waypoints,
even if there are many more than in the example.

MANDATORY FINAL CHECK:

Before finishing the response, verify that:

1. The number of Placemarks is exactly
   the number requested by the user.

2. Waypoint indices start at 0
   and end at N-1, without gaps.

3. Each waypoint has the correct coordinates.

4. Each altitude matches the request, including
   any mathematical relationships.

5. Each speed matches the request, including
   any mathematical relationships.

6. Each action belongs to the correct waypoint.

7. The total number of actions is correct.

8. All required action parameters
   are present and have the correct values.

9. The indices of each actionGroup match
   the index of the corresponding waypoint.

10. actionIds are consecutive and start
    at 0 within each group.

"""
# """11. distance and duration were calculated
#     using all the required segments.
#
# """
f"""11. All XML tags are closed correctly.

12. The document contains exactly one
    root kml element and one Document element.

13. No invented waypoints, actions,
    or parameters are present.

This verification must not appear in the output.

FINAL RULES:

- Return only the XML document.
- No explanations, questions, or Markdown code blocks.
- Do not copy data from the example.
- Do not invent waypoints or actions.
- Do not add unrelated content to the document.
- IMPORTANT: Close all tags correctly like in the example. 
- Stop immediately after </kml>.
""")


def units_rules():
    return ("""

UNIT OF MEASUREMENT RULES:

- Altitudes"""
# " and distances"
""": meters (m).
- Speeds: meters per second (m/s).
- Waiting times"""
# " and durations"
""": seconds (s).
- Coordinates and angles: degrees.
- Focal lengths: millimeters (mm).

Convert all values to the required units.

Conversion rules:
- km to m: multiply by 1000.
- km/h to m/s: divide by 3.6.
- min to s: multiply by 60.

Decimal speeds are allowed.
Never round speeds to integers.

Perform all mathematical operations using consistent units.
Round converted speeds to two decimal places only
after completing all calculations.

Preserve the required output structure.
Write numerical fields without unit symbols.

""")


# ========================== BENCHMARK 2 ==========================

_COORDINATE_RULES = """Return one compact JSON object only. Read the moves only from ROUTE TO PROCESS.
Copy the starting latitude to start_point.lat and longitude to start_point.lon.
Preserve both signs and all digits. Keep the start separate from the moves.

Count the distance-direction pairs in the route before writing the array.
One pair is one move, including a diagonal. Keep every repeated move in order.
Copy distances in meters as given.
Write exactly one array item per move. Close the array and object immediately
after the last move. Do not output calculations, comments or extra fields.
"""


def get_assisted_prompt():
    return _COORDINATE_RULES + """
Fill directions. Each item has just two numbers: distance in meters and bearing
in degrees clockwise from north. Python will calculate the coordinates.

For each move, copy its distance and look up its whole direction word below.
Use the mapping only to translate that word. Never list the mapping itself.
north = 0       south = 180
east = 90       west = 270
northeast = 45  southwest = 225
southeast = 135 northwest = 315

Check each pair against the route, including the last one. Keep the full
distance for a diagonal. Do not split it, add moves or merge repetitions.

EXAMPLE ONLY
From latitude -45.0 and longitude -7.25, move 36 meters northwest.
{"start_point":{"lat":-45.0,"lon":-7.25},"directions":[{"distance":36,"bearing":315}]}

IMPORTANT: Use the example for structure only. Do NOT copy its data.
Read the start and all moves from ROUTE TO PROCESS.
Return one distance-bearing pair per requested move.
"""


def get_non_assisted_prompt():
    return _COORDINATE_RULES + """
Fill new_coordinates with arrival points only. Each item contains lat and lon
in decimal degrees. Begin at start_point. Do not put start_point in the array.

For each move of d meters, use the current latitude and longitude as a pair.
Compute the small changes in millionths of a degree first:
- For north, south, east or west, use u = d * 8.98311175.
- For a diagonal, use u = d * 6.35201922 for each axis.
- If the move has an east or west component, compute
  v = u / cos(current_lat * pi / 180). Use the latitude before this move.

Pick one pair of signed changes (dy, dx) for the direction:
north (+u, 0)       south (-u, 0)       east (0, +v)        west (0, -v)
northeast (+u, +v)  southeast (-u, +v)  southwest (-u, -v)  northwest (+u, -v)

Convert the changes to degrees before adding them:
new_lat = current_lat + dy / 1000000
new_lon = current_lon + dx / 1000000

A zero change leaves that coordinate unchanged. North increases latitude
and east increases longitude, even for negative values. Check the decimal
places. Append the arrival once, then use its unrounded values for the next
move. Round only the output coordinates to 7 decimal places.

EXAMPLE ONLY
From latitude -45.0 and longitude -7.25, move 36 meters northwest.
{"start_point":{"lat":-45.0,"lon":-7.25},"new_coordinates":[{"lat":-44.9997713,"lon":-7.2503234}]}

IMPORTANT: Use the example for structure only. Do NOT copy its data.
Read the start and all moves from ROUTE TO PROCESS.
Calculate one new arrival per requested move.
"""
