# 개미인기종목 preview

- Broadcast plugin catalogue only, never auto-add on the normal broadcast host. Preview sample: `/broadcast?kr-rank-demo=1` on the Pages PR alias. No live data in the sample. Rank, name, price and change are one line per stock.
- Provider: read-only `ka00198` (recent 1 minute) once, request current KRW price and change for the returned symbols in one `ka10095` batch. Do not use the ranking response's historical quote.
- Origin route is off unless explicitly enabled. Before enabling a real feed for the broadcast UI, verify the real TR response and confirmed row times on an authorized host during a domestic session. Then establish an owner-private binding and confirm Kiwoom/market-data permissions before showing data to the public. This draft deliberately does not publish live quotes to Pages. No change to existing production deployment or widgets.
