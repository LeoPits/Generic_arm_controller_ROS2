from launch import LaunchDescription
from launch.actions import IncludeLaunchDescription, TimerAction
from launch.launch_description_sources import PythonLaunchDescriptionSource
from launch_ros.actions import Node
from launch_ros.substitutions import FindPackageShare


def generate_launch_description():
    fr3_sim = IncludeLaunchDescription(
        PythonLaunchDescriptionSource(
            [FindPackageShare("franka_gazebo_bringup"), "/launch/gazebo_franka_arm_example_controller.launch.py"]
        ),
        launch_arguments={
            "robot_type": "fr3",
            "load_gripper": "true",
            # controller di esempio lasciato al default (gravity_compensation_example_controller):
            # fallisce ad attivarsi su questa sim (state interface F/T assente, verificato) ma
            # l'errore è innocuo — joint_state_broadcaster si attiva comunque prima del fallimento.
            "rviz": "false",
        }.items(),
    )

    # franka_gazebo_bringup carica un controller di esempio hardcoded (config baked-in nell'xacro,
    # non sovrascrivibile da launch arg) — qui aggiungiamo joint_trajectory_controller a runtime
    # con un file di parametri proprio, stesso pattern di arm_gz_bringup/launch/ur10e.launch.py
    joint_trajectory_controller_spawner = TimerAction(
        period=8.0,
        actions=[
            Node(
                package="controller_manager",
                executable="spawner",
                arguments=[
                    "joint_trajectory_controller",
                    "--controller-type",
                    "joint_trajectory_controller/JointTrajectoryController",
                    "--param-file",
                    [FindPackageShare("arm_gz_bringup"), "/config/fr3_controllers_gz.yaml"],
                    "-c",
                    "/controller_manager",
                ],
                output="screen",
            )
        ],
    )

    return LaunchDescription([fr3_sim, joint_trajectory_controller_spawner])

