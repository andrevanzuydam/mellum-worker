# Home photos for the camera check

34 photos from Wikimedia Commons, fetched 2026-12-18 as 1024 px thumbnails, to measure Mirage (Cactus Compute's
vision model, `cactus-compute` 4.3.1) on the kind of picture a home camera sends. The photos are not committed;
`labels.jsonl` holds each one's Commons title, page, licence and author, so the set can be fetched again.

Each row also holds my label from looking at the photo (place, and whether a person, a vehicle or an animal is in it,
and whether it is night) and Mirage's describe output with masks and boxes left out.

Licences are as Commons gives them: CC0, public domain, no known restrictions, CC BY 2.0/3.0/4.0 and
CC BY-SA 2.0/3.0/4.0. Credit goes to the authors named per row.

Scored with the words Mirage uses (person, man, woman, boy, hand; car, van, bus, pickup truck; dog, cat, kitten),
objects at score 0.3 or more:

| Check | Found | False alarms |
|---|---|---|
| Person | 5/5 | 2/29 |
| Vehicle | 5/5 | 1/29 |
| Animal | 2/5 | 0/29 |
| Night | 3/3 | 1/31 |

Median describe time 1.2 s on an M3 Max.
