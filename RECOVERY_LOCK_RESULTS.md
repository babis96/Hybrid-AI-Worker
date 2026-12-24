# Recovery lock evidence

Tested SHA: 591e7daea799457ebfcc1bf64dda6954189f2c78
User-supplied Ubuntu log: 2026-12-24.
Targeted recovery tests: 4/4 OK in 1.102s.
Full regression: 234/234 OK in 19.681s.
Tracemalloc identified two unclosed connections in test_parallel_rate.py lines 19 and 25; corrected subsequently in 5a5e0d23, not yet retested.
No live deployment or previous-boot recovery certified.
