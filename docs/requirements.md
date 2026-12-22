# Dashboard requirements

IDs match the submitted Part 1 report, so keep them in commits and tests. Requirements that concern only the wearable are left out.

## Functional
| ID | Requirement | Priority |
|---|---|---|
| FR-06 | Flag any result below a configurable confidence threshold (default 90%) as "needs review" | Must |
| FR-09 | Receive a finished session uploaded over Wi-Fi or a phone hotspot | Must |
| FR-10 | Show detections on an orchard map: red pins for scab, orange for "needs review" | Must |
| FR-11 | Open the image, class, confidence, location and time behind any pin | Must |
| FR-12 | State on every result that it is a screening aid to be confirmed by an expert | Must |
| FR-17 | Show vetted treatment advice for scab, in Arabic and English | Should |
| FR-18 | Require a login, and encrypt data between device and dashboard | Should |
| FR-19 | Let the user confirm or reject a detection, saving the label for retraining | Should |
| FR-21 | Compare scans of the same orchard over time | Could |

FR-20 (bounding boxes) comes later in Part 2. Leave room for several boxes per image; do not build it now.

## Non-functional
| ID | Target |
|---|---|
| NFR-03 | Detections within 5 m of the true position in at least 90% of checks |
| NFR-11 | A first-time user finds the map and reads a result within 3 minutes, without help (tested with 3 to 5 growers) |
| NFR-12 | Works in Arabic (right-to-left) and English |
| NFR-13 | TLS for traffic, hashed passwords, no default credentials |
| NFR-14 | Images and locations stay on storage the owner controls; images showing people can be deleted |
| NFR-15 | Camera, AI, GPS, storage and dashboard are separate modules |
| NFR-17 | Every result shows its confidence and is never presented as certain |

## Users
| User | Goal | Needs |
|---|---|---|
| Grower | Decide where to inspect and treat | A clear map of problem trees; simple advice in Arabic or English |
| Agronomist or specialist | Check what the AI flagged; keep the advice correct | The image, class and confidence behind each pin; can edit advice |
| Student and supervisor | Evaluate the system | Logs and exported results |

## Data model in the report
- **Session**: session ID, orchard ID, device ID, start, end, status
- **Frame**: frame ID, session ID, camera, time, latitude, longitude, image path, blurred flag
- **Detection**: detection ID, frame ID, class, confidence, needs-review flag, user feedback
- **Disease**: name, description, advice in English, advice in Arabic, source
- **Orchards and users** exist on the server only. One farmer owns many orchards; one orchard has many scans.

Compute "needs review" from class, confidence and threshold instead of storing it, or changing the threshold will leave old values behind.

## Suggested milestones
1. Upload, storage and validation, with tests
2. Map, pins and detection detail, working on a phone
3. Confirm and reject; settings
4. Arabic and English throughout
5. Login, roles, device authentication, deleting images
6. Scan history and comparison; export of confirmed and rejected labels

Login comes before the dashboard is ever reachable from another machine.
