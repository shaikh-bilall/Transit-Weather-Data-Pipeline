"""The data/db/ CSV contract shared with Transit-Weather-DB-Interface.

Table shapes (columns, types, NOT NULL, keys and foreign keys) are read from
schema.sql itself, never copied into Python. What the DDL cannot express (file
layout, encoding, value formats and a few rules) is defined once in this package,
for both the writers and the validator.
"""
