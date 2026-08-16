from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument, ExecuteProcess, IncludeLaunchDescription, TimerAction
from launch.conditions import IfCondition
from launch.launch_description_sources import PythonLaunchDescriptionSource
from launch.substitutions import LaunchConfiguration, PathJoinSubstitution
from launch_ros.substitutions import FindPackageShare


def generate_launch_description():
    """
    Un solo comando per accendere un braccio: sim/controller Gazebo (questo
    package) + IK/FK/gripper/task (generic_arm_controller), selezionati
    entrambi dallo stesso argomento robot:=.

    Richiede che esistano, con lo stesso nome robot:
      - arm_gz_bringup/launch/<robot>.launch.py      (bringup Gazebo)
      - generic_arm_controller/config/robots/<robot>.yaml (profilo di controllo)

    Esempio:
      ros2 launch arm_gz_bringup bringup.launch.py robot:=fr3 enable_llm:=false
      ros2 launch arm_gz_bringup bringup.launch.py robot:=ur10e open_chat:=true
    """
    robot_arg = DeclareLaunchArgument(
        'robot', default_value='ur10e',
        description=(
            'Robot da avviare - seleziona sia arm_gz_bringup/launch/<robot>.launch.py '
            'sia generic_arm_controller/config/robots/<robot>.yaml.'
        ),
    )
    enable_realsense_arg = DeclareLaunchArgument('enable_realsense', default_value='false')
    enable_qb_arg = DeclareLaunchArgument('enable_qb', default_value='false')
    enable_llm_arg = DeclareLaunchArgument('enable_llm', default_value='true')
    open_chat_arg = DeclareLaunchArgument(
        'open_chat', default_value='false',
        description=(
            'Se true, apre automaticamente "ros2 run llm_app chatlive" in una nuova '
            'finestra terminator (richiede X11/DISPLAY, come RViz/Gazebo - vedi '
            'xhost +local:docker). Ha senso solo con enable_llm:=true (default).'
        ),
    )

    robot = LaunchConfiguration('robot')

    sim_bringup = IncludeLaunchDescription(
        PathJoinSubstitution([
            FindPackageShare('arm_gz_bringup'), 'launch', [robot, '.launch.py'],
        ]),
    )

    controller_bringup = IncludeLaunchDescription(
        PathJoinSubstitution([
            FindPackageShare('generic_arm_controller'), 'launch',
            'robot_vision_ik_traj_setup.launch.py',
        ]),
        launch_arguments={
            'robot': robot,
            'enable_realsense': LaunchConfiguration('enable_realsense'),
            'enable_qb': LaunchConfiguration('enable_qb'),
            'enable_llm': LaunchConfiguration('enable_llm'),
        }.items(),
    )

    # llm_app parte con 3s di ritardo (vedi robot_vision_ik_traj_setup.launch.py) e poi
    # deve ancora fare wait_for_service sui client + configure/activate lifecycle: 8s totali
    # danno margine perché il server /skill/llm_app sia pronto prima che chatlive lo interroghi.
    chat_window = TimerAction(
        period=8.0,
        actions=[
            ExecuteProcess(
                # -x (non -e): consuma il resto degli argv come comando+argomenti
                # diretti, senza bisogno che terminator faccia parsing di una stringa
                # con virgolette annidate (ExecuteProcess non passa per una shell qui).
                cmd=[
                    'terminator', '-x', 'bash', '-c',
                    'source /home/rosuser/ros2_ws/install/setup.bash '
                    '&& ros2 run llm_app chatlive; exec bash',
                ],
                output='screen',
                condition=IfCondition(LaunchConfiguration('open_chat')),
            )
        ],
    )

    return LaunchDescription([
        robot_arg,
        enable_realsense_arg,
        enable_qb_arg,
        enable_llm_arg,
        open_chat_arg,
        sim_bringup,
        controller_bringup,
        chat_window,
    ])
