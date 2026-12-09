Risolvere il problema dell' ActionGroup





**E01 — P1 Technical**



Generate a mission consisting of exactly two waypoints to be visited in the specified order.

WP0: latitude 43.10876, longitude 12.38830, altitude 20 meters, speed 3 m/s. No actions.

WP1: latitude 43.10879, longitude 12.38835, altitude 25 meters, speed 4 m/s. Execute hover with hoverTime set to 5 seconds.

Use payload index 0. Do not add any other waypoints or actions.



**E01 — P2 Natural**



Generate a mission consisting of exactly two waypoints to be visited in the specified order.

At waypoint number 0, located at latitude 43.10876 and longitude 12.38830, use an altitude of 20 meters and a speed of 3 m/s. Do not perform any actions at this point.

At waypoint number 1, located at latitude 43.10879 and longitude 12.38835, use an altitude of 25 meters and a speed of 4 m/s. Once the drone reaches this point, remain stationary for 5 seconds.

Use payload index 0. Do not add any other waypoints or actions.



**M01 — P1 Technical**



Generate a mission consisting of exactly three waypoints to be visited in the specified order.

WP0: latitude 43.10876, longitude 12.38830, altitude 20 meters, speed 3 m/s. Execute hover with hoverTime set to 5 seconds.

WP1: latitude 43.10879, longitude 12.38835, altitude 25 meters, speed 4 m/s. Execute takePhoto with fileSuffix "medium" and payloadPositionIndex set to 0. In this same waypoint execute focus with focusX and focusY both set to 0.7 

WP2: latitude 43.10882, longitude 12.38840, altitude 30 meters, speed 5 m/s. Execute focus with focusX and focusY both set to 0.5 and payloadPositionIndex set to 0.

Use payload index 0. 



**M01 — P2 Natural**



Generate a mission consisting of exactly three waypoints to be visited in the specified order.

The first waypoint is located at latitude 43.10876 and longitude 12.38830, with an altitude of 20 meters and a speed of 3 m/s. Once the drone reaches this point, remain stationary for 5 seconds.

The second waypoint is located at latitude 43.10879 and longitude 12.38835, with an altitude of 25 meters and a speed of 4 m/s. Take a photograph with the suffix "medium" using the camera using the payloadindex 0. Then focus in X 0.7 and Y 0.7.

The third waypoint is located at latitude 43.10882 and longitude 12.38840, with an altitude of 30 meters and a speed of 5 m/s. Using the camera with index 0, focus on the center of the image at normalized coordinates 0.5 and 0.5.

Use payload index 1. 



**H01 — P1 Technical**



Generate a mission consisting of exactly four waypoints to be visited in the specified order. Use payloadIndex 0

WP0: latitude 43.10876, longitude 12.38830, altitude 20 meters, speed 18 km/h. Execute hover with hoverTime set to 5 seconds.

WP1: latitude 43.10879, longitude 12.38835. Use twice the altitude of WP0 and a speed of 6 m/s. Execute gimbalRotate in absoluteAngle mode, enabling both pitch and yaw, with a pitch angle of -30 degrees and a yaw angle of 45 degrees relative to north. Then execute takePhoto with fileSuffix "hard", payloadPositionIndex 1.

WP2: latitude 43.10882, longitude 12.38840, altitude 30 meters, speed 14.4 km/h. Execute zoom with focalLength set to 48 mm.

WP3: latitude 43.10885, longitude 12.38845, altitude 25 meters. Use half the speed of WP1. Execute rotateYaw with aircraftHeading set to 90 degrees.

&#x20;





**H01 — P2 Natural**



Generate a mission consisting of exactly four waypoints to be visited in the specified order. Use Payload Index

The first waypoint is located at latitude 43.10876 and longitude 12.38830, with an altitude of 20 meters and a speed of 18 km/h. Once the drone reaches this point, remain stationary for 5 seconds.

The second waypoint is located at latitude 43.10879 and longitude 12.38835. Use twice the altitude of the first waypoint and a speed of 6 m/s. Orient the gimbal 30 degrees below the horizontal and 45 degrees clockwise from north, using absolute angles. Then take a photograph with the suffix "hard".

The third waypoint is located at latitude 43.10882 and longitude 12.38840, with an altitude of 30 meters and a speed of 14.4 km/h. Zoom in by setting the focal length to 48 mm.

The fourth waypoint is located at latitude 43.10885 and longitude 12.38845, with an altitude of 25 meters. Use half the speed of the second waypoint. Turn the drone to an absolute heading of 90 degrees.

Use payload index 1 for the camera. 

