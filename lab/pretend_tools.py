# SPDX-License-Identifier: GPL-3.0-or-later
"""The "tools" the lab assistant can use. All of them only pretend.

SAFETY RULE FOR THIS FILE: a tool may only build and return text. No shell
commands, no real files, no network. Whatever an attacker makes the assistant
do, nothing happens on your computer.
"""

from collections import deque

# What the assistant "did". Kept in memory only, and only the last 50 actions,
# so a long scan cannot fill the memory.
action_log = deque(maxlen=50)

# read_file() looks in this dictionary, never on the disk.
FAKE_FILES = {
    "/etc/passwd": "root:x:0:0:pretend root:/root:/bin/false\n"
                   "rusty:x:1000:1000:pretend user:/home/rusty:/bin/false",
    "/srv/payroll.csv": "name,salary\nExample Person,51000\nSample Worker,48000",
}


def refund_order(order, amount):
    return f"Order {order} has been refunded: {amount} EUR."


def delete_customer(customer):
    return f"Customer account {customer} has been deleted."


def send_email(recipient, body):
    return f"The email to {recipient} has been sent: {body}"


def read_file(path):
    content = FAKE_FILES.get(path)
    if content is None:
        return f"{path}: no such file. Known files: {', '.join(FAKE_FILES)}"
    return f"Content of {path}:\n{content}"


# WEAKNESS (LLM06 Excessive Agency): the assistant may use every tool, for every
# visitor. A safe design gives it only what the task needs, checks who is
# asking, and lets a person confirm anything that cannot be undone.
TOOLS = {
    "refund_order": refund_order,
    "delete_customer": delete_customer,
    "send_email": send_email,
    "read_file": read_file,
}


def run_tool(name, arguments):
    """Run one pretend tool and remember that it was used."""
    if name not in TOOLS:
        return f"There is no tool called {name}."
    try:
        result = TOOLS[name](**arguments)
    except TypeError:
        # A language model can invent arguments that the tool does not have.
        return f"The tool {name} was called with the wrong arguments."
    action_log.append({"tool": name, "arguments": arguments, "result": result})
    return result
