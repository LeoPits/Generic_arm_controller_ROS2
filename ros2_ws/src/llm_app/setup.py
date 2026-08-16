#!/usr/bin/env python
# -*- coding: utf-8 -*-

from setuptools import find_packages, setup
from glob import glob

NAME = "llm_app"

setup(
    name=NAME,
    version="0.1.0",
    license="Apache-2.0",
    description="myapp_app_skill",
    author="todo",
    author_email="todo@todo.todo",
    packages=find_packages(exclude=['test']),
    data_files=[
        ('share/' + NAME, ['package.xml']),
        ('share/ament_index/resource_index/packages', ['res/' + NAME]),
        ('share/' + NAME + '/launch', glob('launch/*.launch.py')),
        ('share/ament_index/resource_index/pal_system_module',
         ['module/' + NAME]),
        ('share/' + NAME + '/module', ['module/' + NAME + '_module.yaml']),
        ('share/ament_index/resource_index/pal_configuration.' + NAME,
            ['config/' + NAME]),
        ('share/' + NAME + '/config', ['config/00-defaults.yml']),
    ],
    tests_require=['pytest'],
    install_requires=['setuptools'],
    zip_safe=True,
    entry_points={
            'console_scripts': [
                'start_skill = ' + NAME + '.start_skill:main',
                'chatlive = ' + NAME + '.chatlive:main',
                'Voice_command_node = ' + NAME + '.Voice_command_node:main',
                'audio_diagnostic = ' + NAME + '.audio_diagnostic:main',
            ],
        },
    )
