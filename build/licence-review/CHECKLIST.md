# Transit data terms: pages to read by hand

Ten agencies whose data terms an automated reader could not open. Each is already credited by name in the atlas. This check is to find out whether any of them asks for specific wording, or limits what may be done with the data.

Open each address in a browser. If it fails, search the agency's site for "developer", "GTFS" or "open data". If nothing turns up, email the agency (a draft is at the end).

## What to look for on each page

1. **Credit:** does it prescribe an exact credit line or notice? Copy it word for word.
2. **Disclaimer:** must you display a statement that the agency does not guarantee the data, or that you are not affiliated with it? Copy it.
3. **Changes:** does it forbid modifying the data or making derived works? (The atlas computes statistics from schedules and does not republish them.)
4. **Commercial use:** is it limited to non-commercial use, or does it need a signed agreement or a fee? This matters only if the data later goes into something sold.
5. **Date:** note the day you read it.

Write the answers under each agency below, or paste the text to Claude. Exact wording goes into `build/agency-notices.json`, and the atlas is rebuilt.

## Two where the atlas already carries wording to compare

- [ ] **C-TRAN** (Portland, OR–WA)
  https://c-tran.com/about-c-tran/business/c-tran-gtfs-data
  The atlas shows the prescribed notice as recorded at a first reading. Compare it word for word with the notice on the page (it begins "Reproduced with permission granted by C-TRAN."). Note the punctuation around "as is".

- [ ] **Metra** (Chicago)
  https://metra.com/gtfs-realtime-api-key-request-license-agreement
  The atlas says: "Schedule data obtained from Metra and downloaded on 25 November 2026. This site is not sponsored, affiliated, or operated by Metra." Check three things: that the page asks for the "not sponsored, affiliated, or operated" statement in those words; whether it asks for the date and the time of download; and whether this agreement covers the static schedule file or only the real-time feed. The first reading recorded "Licensee must not modify or delete Data."

## Eight never read

- [ ] **Utah Transit Authority** (Salt Lake City, Ogden–Layton, Provo–Orem)
  Old address, now dead: http://developer.rideuta.com/TermsOfUse.aspx
  Try https://www.rideuta.com and search "developer". An unverified third-party catalogue gives the credit line "Route and departure data provided by permission of UTA". Confirm or correct it.

- [ ] **LA Metro**, bus and rail (Los Angeles, Riverside–San Bernardino)
  https://developer.metro.net/terms-conditions/
  The site timed out for the automated reader. Metro's own code repository points to this page for its terms.

- [ ] **LADOT** (Los Angeles)
  https://www.ladottransit.com/dla.html
  Unverified search snippets suggest a licence agreement with no fee. Look for a required notice.

- [ ] **Pasadena Transit** (Los Angeles)
  https://www.cityofpasadena.net/pasadena-transit/real-time-applications/
  Unverified snippets say developers must contact the city for feeds.

- [ ] **Dallas DART** (Dallas–Fort Worth, Denton–Lewisville)
  https://www.ridedart.com/developer-resources
  Look for a link called "Terms of Use" for the data. The download page at dart.org states no terms. DART's general website notice forbids commercial use of website materials; check whether the data terms say the same.

- [ ] **Westchester Bee-Line** (New York, Bridgeport–Stamford)
  https://planning.westchestergov.com/transportation-planning/gfts-developers-transit-api/transit-api-service-terms-of-service
  The page redirects to a site with a faulty security certificate. If your browser warns you, do not click through; search the county site for "GTFS terms of use" instead.

- [ ] **Massport** (Boston)
  Old address: http://www.massport.com/media/1651/massportdatalicenseagreement.pdf
  The atlas already acknowledges MassDOT, whose agreement names Massport. Check whether Massport's own agreement asks for anything more.

- [ ] **Fredericksburg Regional Transit** (Washington, DC)
  https://www.fredericksburgva.gov/1937/Developer-Resources

## If a page cannot be found: email to the agency

> Subject: Terms for using your GTFS schedule data
>
> Hello,
>
> I used your published GTFS schedule file in a free public study of street and transit connectivity in the 100 largest US urban areas. The study computes summary statistics from the schedules and does not republish the files. Your agency is credited by name.
>
> I could not find your current terms of use for the data. Could you tell me whether you require a particular credit line or notice, and whether any limits apply to this kind of use?
>
> Thank you,
> [name]

## Not on this list, and why

- Atlanta Streetcar, Harford Transit LINK and Charles County VanGo: their feeds were not used in the study.
- MBTA, Worcester, Pioneer Valley, IndyGo, Knoxville and Shore Line East: read on the second pass. See `second_pass_2026-12-03.csv`.
