"""
Who is signed in: the suite's shared implementation.

This module had its own 320-line copy, the sixth. It is a re-export so the names this
module imports keep working, and the code lives in trellis_common.people, which every
module shares. When the rebuild lands, the imports change to
`from trellis_common import people` and this file goes.
"""

from trellis_common.people import *          # noqa: F401,F403
from trellis_common.people import (           # noqa: F401
    HEADER, Person, _read, account, archived, chair_group_labs, chair_groups, current,
    demo_lab_ids, demo_people, directory_path, display_names, everyone, in_demo, labs,
    labs_for, lab_name, membership, membership_labs, memberships, people, people_for,
    public_url, shown, suite_path,
)
