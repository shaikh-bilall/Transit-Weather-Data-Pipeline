"""Checking the data/db/ table CSVs against the contract, as the database loader will read them.

A row that repeats an earlier row of the same file exactly is allowed, since the
database drops such duplicates on load; a primary key that repeats with other
values is an error.
"""
