# Map mileages prototype

Prototype code that reads course instructions and adds a mileage and GPS position for each line, to
be built into the course editor:

1. Add mileages and positions to existing courses that have none, without driving and measuring them.
2. Design a new course with first mileages and a map, before anyone drives it.

This folder is kept apart from the app (`tsd_rally/`): nothing here is imported or deployed.

## What goes here

- The prototype's code, as it is.
- Sample input (course instructions) and the output it produced (mileages and positions), ideally for
  a course whose measured mileages we already know, so the two can be compared.
- Notes: how to run it, which map, geocoding or routing services it calls, whether they need an API key,
  and anything known not to work yet.
