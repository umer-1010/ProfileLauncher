from __future__ import annotations

import json

import pytest

# A trimmed Local State with emoji, non-BMP characters, a missing name and an
# empty name. Real files have many more keys; parsing must ignore them.
LOCAL_STATE = {
    "browser": {"enabled_labs_experiments": []},
    "profile": {
        "info_cache": {
            "Default": {"name": "Person 1", "gaia_name": "Not shown", "active_time": 1.0},
            "Profile 3": {"name": "a11 🚀 sales", "avatar_icon": "x"},
            "Profile 7": {"name": "a3 café"},
            "Profile 12": {"name": "👩‍💻 Dev"},
            "Profile 2": {"name": "A3 café"},
            "Profile 20": {"avatar_icon": "no name key"},
            "Profile 21": {"name": "   "},
            "Profile 30": {"name": "s 2"},
        },
        "last_used": "Default",
    },
}


@pytest.fixture
def local_state_text() -> str:
    return json.dumps(LOCAL_STATE, ensure_ascii=False)


@pytest.fixture
def user_data_dir(tmp_path, local_state_text):
    d = tmp_path / "User Data"
    d.mkdir()
    (d / "Local State").write_text(local_state_text, encoding="utf-8")
    return d
