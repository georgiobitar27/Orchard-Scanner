# Design brief

## The question it answers
"Which trees should I go and check, and why?" The grower interviewed for the project sprays about 15 times a season, at $400 or more each time, and sprays every tree because problems are found late. Only 1 of his 12 orchards can be reached by tractor; the rest are worked on foot.

## Who and where
- **Grower:** on a phone, standing in the orchard, in sunlight, possibly with weak signal. May prefer Arabic. Not technical. This is the main user.
- **Agronomist:** often on a laptop, working through a queue of uncertain images.
- **Jury:** on a projector, for a few minutes.

## Screens promised in the report
1. **Orchard map:** the latest scan as pins, over satellite or street map, filtered by date and class
2. **Detection details:** image, class, confidence, time, position, confirm and reject
3. **Scan history:** past scans per orchard, comparing the number and location of problems
4. **Advice:** vetted general advice for scab, in Arabic and English, marked as a screening aid
5. **Settings:** login, confidence threshold, upload settings

They need not be five separate pages.

## What matters
- The leaf photo is the evidence. Give it room.
- Neighbouring frames see the same tree, so pins pile up. Grouping them into "places to check" is probably more useful than one pin per image.
- Never rely on colour alone for red and orange: use shape, icon or label too.
- Large touch targets, strong contrast, readable outdoors.
- Design the empty, loading, error, no-GPS and offline states, not only the full map.
- In right-to-left mode mirror the layout, but not the map or the photos.
- Georgio wants it to look distinctive and professional, not like a generic admin template or like v0.1.

## Later, not now
- **Tree map:** numbered rows and trees, so a result reads "row 4, tree 12, left side", ideally learned from the GPS track of the first walk. This is the preferred answer to blurry satellite photos and to GPS error, and it lets the product reach new orchards without a drone. Avoid design choices that would block it.
- Olive trees, more disease classes, more growers.
