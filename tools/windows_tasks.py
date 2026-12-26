"""The two Windows scheduled tasks that start Sampati by itself (R61). No administrator rights needed.

One runs at sign-in. The other looks every few minutes and starts Sampati again if all of it stopped.
"""

from __future__ import annotations

import os
import subprocess
import sys
import tempfile
from pathlib import Path
from xml.sax.saxutils import escape

ROOT = Path(__file__).resolve().parent.parent
SIGN_IN_TASK = "Sampati start at sign-in"
CHECK_TASK = "Sampati check"
CHECK_EVERY = "PT5M"
# Windows would otherwise skip a laptop on battery, end the task after 72 hours and give Sampati less
# processor time than other programs (priority 7).
COMMAND_SECONDS = 30.0
TASK_XML = """<?xml version="1.0" encoding="UTF-16"?>
<Task version="1.2" xmlns="http://schemas.microsoft.com/windows/2004/02/mit/task">
  <Triggers>{trigger}</Triggers>
  <Principals><Principal id="Author"><UserId>{user}</UserId>
    <LogonType>InteractiveToken</LogonType><RunLevel>LeastPrivilege</RunLevel></Principal></Principals>
  <Settings>
    <MultipleInstancesPolicy>IgnoreNew</MultipleInstancesPolicy>
    <DisallowStartIfOnBatteries>false</DisallowStartIfOnBatteries>
    <StopIfGoingOnBatteries>false</StopIfGoingOnBatteries>
    <StartWhenAvailable>true</StartWhenAvailable>
    <ExecutionTimeLimit>PT0S</ExecutionTimeLimit>
    <Priority>5</Priority>
  </Settings>
  <Actions Context="Author"><Exec><Command>{command}</Command>
    <Arguments>{arguments}</Arguments><WorkingDirectory>{folder}</WorkingDirectory></Exec></Actions>
</Task>
"""


def _schtasks(*args: str) -> bool:
    try:
        done = subprocess.run(
            ["schtasks", *args],
            stdin=subprocess.DEVNULL,
            capture_output=True,
            check=False,
            timeout=COMMAND_SECONDS,
        )
    except subprocess.TimeoutExpired:
        return False
    return done.returncode == 0


def task_xml(trigger: str, script: Path, arguments: str) -> str:
    user = f"{os.environ['USERDOMAIN']}\\{os.environ['USERNAME']}"
    return TASK_XML.format(
        trigger=trigger.format(user=escape(user)),
        user=escape(user),
        # pythonw has no window, so nothing flashes on the screen at every check.
        command=escape(str(Path(sys.executable).with_name("pythonw.exe"))),
        arguments=escape(f'"{script}" {arguments}'),
        folder=escape(str(script.parent.parent)),
    )


def _create(name: str, xml: str) -> bool:
    with tempfile.TemporaryDirectory() as folder:
        file = Path(folder) / "task.xml"
        file.write_text(xml, encoding="utf-16")
        return _schtasks("/Create", "/TN", name, "/XML", str(file), "/F")


def turn_on(script: Path, arguments: str) -> bool:
    at_sign_in = "<LogonTrigger><Enabled>true</Enabled><UserId>{user}</UserId></LogonTrigger>"
    often = (
        f"<TimeTrigger><Repetition><Interval>{CHECK_EVERY}</Interval></Repetition>"
        "<StartBoundary>2026-01-01T00:00:00</StartBoundary><Enabled>true</Enabled></TimeTrigger>"
    )
    done = _create(SIGN_IN_TASK, task_xml(at_sign_in, script, f"--signed-in {arguments}")) and _create(
        CHECK_TASK, task_xml(often, script, arguments)
    )
    if not done:
        turn_off()  # never half on
    return done


def turn_off() -> bool:
    for name in (SIGN_IN_TASK, CHECK_TASK):
        _schtasks("/Delete", "/TN", name, "/F")
    return not is_on()


def is_on() -> bool:
    return any(_schtasks("/Query", "/TN", name) for name in (SIGN_IN_TASK, CHECK_TASK))
