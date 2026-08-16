from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument, IncludeLaunchDescription, TimerAction
from launch.launch_description_sources import PythonLaunchDescriptionSource
from launch.substitutions import LaunchConfiguration, PathJoinSubstitution
from launch_ros.actions import Node
from launch_ros.substitutions import FindPackageShare


def generate_launch_description():
    ur_type = LaunchConfiguration("ur_type")

    declared_arguments = [
        DeclareLaunchArgument("ur_type", default_value="ur10e",
                              description="Type of UR robot (ur5e, ur10e, ...)"),
    ]

    # Il mondo di default di gz-sim (empty.sdf) non carica il plugin Sensors:
    # senza di esso la camera in ur_camera_gripper_gz.urdf.xacro non viene mai
    # renderizzata né pubblicata, nemmeno sul transport interno di Ignition.
    world_file = PathJoinSubstitution([
        FindPackageShare("arm_gz_bringup"), "worlds", "empty_camera.sdf",
    ])

    ur_sim = IncludeLaunchDescription(
        PythonLaunchDescriptionSource(
            [FindPackageShare("ur_simulation_gz"), "/launch/ur_sim_control.launch.py"]
        ),
        launch_arguments={
            "ur_type": ur_type,
            "description_package": "arm_gz_bringup",
            "description_file": "ur_camera_gripper_gz.urdf.xacro",
            "runtime_config_package": "arm_gz_bringup",
            "controllers_file": "ur_controllers_gz.yaml",
            "world_file": world_file,
        }.items(),
    )

    gripper_spawner = TimerAction(
        period=8.0,
        actions=[
            Node(
                package="controller_manager",
                executable="spawner",
                arguments=["robotiq_gripper_controller", "-c", "/controller_manager"],
                output="screen",
            )
        ],
    )

    # Il sensore camera in ur_camera_gripper_gz.urdf.xacro vive solo dentro Ignition
    # Gazebo (topic /camera_sensor/image_raw in transport gz): senza questo bridge
    # nessun nodo ROS 2 (es. aruco_single) riceve mai un'immagine.
    camera_bridge = Node(
        package="ros_gz_bridge",
        executable="parameter_bridge",
        arguments=[
            "/camera_sensor/image_raw@sensor_msgs/msg/Image[ignition.msgs.Image",
            "/camera_sensor/camera_info@sensor_msgs/msg/CameraInfo[ignition.msgs.CameraInfo",
        ],
        remappings=[
            ("/camera_sensor/image_raw", "/camera_sensor/realsense_camera/image_raw"),
            ("/camera_sensor/camera_info", "/camera_sensor/realsense_camera/camera_info"),
        ],
        output="screen",
    )

    return LaunchDescription(declared_arguments + [ur_sim, gripper_spawner, camera_bridge])
