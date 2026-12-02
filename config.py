

#MISSION LIMITS

#Geographic coordinates
MIN_LAT = -90
MAX_LAT = 90

MIN_LON = -180
MAX_LON = 180

#Waypoint altitude and speed
MIN_ALTITUDE = 0.1
MIN_SPEED = 0.1

#To be defined according to the actual drone
#configuration and operational constraints.
MAX_ALTITUDE = 100
MAX_SPEED = 100


#ACTION PARAMETERS



MIN_FOCUS = 0.0
MAX_FOCUS = 1.0


MIN_GIMBAL_ANGLE = -180
MAX_GIMBAL_ANGLE = 180

MAX_FILE_SUFFIX_LENGTH = 50

MIN_HOVER_TIME = 0
MAX_HOVER_TIME = 100000

#Aircraft yaw angle
MIN_AIRCRAFT_HEADING = -180
MAX_AIRCRAFT_HEADING = 180

#Zoom focal length
MIN_FOCAL_LENGTH = 0

# Supported payload positions
PAYLOAD_INDICES = [0, 1, 2]


#DJI CONFIGURATION


#Test configuration: verify with actual hardware.
DRONE_ENUM = 60
PAYLOAD_ENUM = 42
PAYLOAD_INDEX = 0

RTH_HEIGHT = 30
TAKEOFF_SECURITY_HEIGHT = 30


