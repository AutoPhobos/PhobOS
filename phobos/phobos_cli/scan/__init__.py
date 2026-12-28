# SPDX-License-Identifier: GPL-3.0-or-later
"""`phobos scan`: security tests for AI chat services.

  command.py   the steps of a scan, from the authorization to the report
  target.py    talks to the service under test
  probes.py    the built-in attacks and how success is recognized
  external.py  runs garak and promptfoo
  report.py    writes report.html and report.json
"""
