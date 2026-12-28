// Calendar: today's agenda from the calendar links in the plugin's own settings.
//
// LaraPaper polls the links (the polling URL is the links field, one link per line, webcal:// read as https://), expands
// each calendar's events with its iCal parser (repeating events, moved and cancelled occurrences, time zones; every
// occurrence from a week back to 45 days ahead, DTSTART and DTEND with their UTC offset, all_day), and runs this
// transform on the result: one link gives {ical: [...]}, several give {IDX_0: {ical: [...]}, IDX_1: ...} in the order
// of the links, and a link that failed gives {error: ...}. The output is the layouts' variables
// (shared.liquid): today's all-day events, the timed ones marked past, now, next or later, the calendars that could not
// be read and, with "Fill the screen" on, the coming days that have events (each screen shows as many as it holds). Times are the LaraPaper user's time zone.

const MAX_EVENTS = 40, MAX_COMING = 120, COMING_DAYS = 45, MAX_TITLE = 90, MAX_PLACE = 60, MAX_NOTE = 120;

function parts(date, zone, options) {
  const out = {};
  for (const p of new Intl.DateTimeFormat('en-US', { timeZone: zone, ...options }).formatToParts(date)) out[p.type] = p.value;
  return out;
}

function localDay(date, zone) {
  const p = parts(date, zone, { year: 'numeric', month: '2-digit', day: '2-digit' });
  return `${p.year}-${p.month}-${p.day}`;
}

function clock(date, zone) {
  const p = parts(date, zone, { hour: 'numeric', minute: '2-digit', hour12: true });
  return `${p.hour}:${p.minute} ${String(p.dayPeriod).toLowerCase()}`;
}

// A time pill's text: 24-hour 09:30 (TRMNL's calendar default), or 12-hour 9:30a.
function pill(date, zone, twelve) {
  if (twelve) {
    const p = parts(date, zone, { hour: 'numeric', minute: '2-digit', hour12: true });
    return `${p.hour}:${p.minute}${String(p.dayPeriod).toLowerCase().charAt(0)}`;
  }
  const p = parts(date, zone, { hour: '2-digit', minute: '2-digit', hourCycle: 'h23' });
  return `${p.hour}:${p.minute}`;
}

// The first line of a description, without the links and dial-in lines Outlook and Teams add.
function note(text) {
  const line = String(text || '').split(/\r?\n/).map((x) => x.trim())
    .find((x) => x && !/^(https?:|_{3,}|-{3,}|Microsoft Teams|Join |Meeting ID|Passcode)/i.test(x));
  return line ? short(line, MAX_NOTE) : '';
}

// Online when the event has a URL or a meeting link (in its URL, place or notes); in person when it has a place.
const ONLINE = /(teams\.microsoft\.com|teams\.live\.com|zoom\.us|meet\.google\.com|webex\.com|facetime\.apple\.com|gotomeeting\.com|whereby\.com|chime\.aws)|^(Microsoft Teams|Zoom|Google Meet|FaceTime|Webex)\b/i;
function meetingMode(event) {
  const url = String(event.URL || '').trim();
  if (url || ONLINE.test(String(event.LOCATION || '')) || ONLINE.test(String(event.DESCRIPTION || ''))) return 'Online';
  return String(event.LOCATION || '').trim() ? 'In person' : '';
}

const yes = (value, fallback) => (value === undefined || value === null || value === '' ? fallback
  : !['no', 'false', '0'].includes(String(value).toLowerCase()));

// The dates from one day (YYYY-MM-DD) up to another, the last one left out; at most `limit` of them.
function datesBetween(first, after, limit) {
  const out = [];
  for (let day = new Date(`${first}T00:00:00Z`); out.length < limit; day = new Date(day.getTime() + 864e5)) {
    const text = day.toISOString().slice(0, 10);
    if (text >= after && out.length) break;
    out.push(text);
    if (text >= after) break;
  }
  return out;
}

// "Wed, Dec 23" for a date.
function dayHeading(day) {
  const p = parts(new Date(`${day}T12:00:00Z`), 'UTC', { weekday: 'short', month: 'short', day: 'numeric' });
  return `${p.weekday}, ${p.month} ${p.day}`;
}

function short(text, limit) {
  text = String(text || '').split(/\s+/).filter(Boolean).join(' ');
  return text.length <= limit ? text : text.slice(0, limit - 1).trimEnd() + '…';
}

function timeRange(start, end, today, zone) {
  const startDay = localDay(start, zone), endDay = localDay(end, zone);
  if (startDay < today) return endDay === today ? `until ${clock(end, zone)}` : 'all day';
  if (endDay > today) return `from ${clock(start, zone)}`;
  const first = clock(start, zone), last = clock(end, zone);
  if (end <= start) return first;
  if (first.slice(-2) === last.slice(-2)) return `${first.slice(0, -3)}–${last}`;
  return `${first}–${last}`;
}

// The calendars in the order LaraPaper polled them: the links field's lines, blank ones left out as it does, each
// named by the same line of the names field.
function calendarsFrom(values) {
  const lines = (text) => String(text || '').split(/\r?\n/).map((line) => line.trim());
  const names = lines(values.calendar_names).filter(Boolean);
  return lines(values.ics_urls).filter(Boolean).map((_, index) => names[index] || `Calendar ${index + 1}`);
}

function agenda(input, now) {
  const trmnl = input.trmnl || {};
  const settings = trmnl.plugin_settings || {};
  const values = settings.custom_fields_values || {};
  const zone = (trmnl.user && trmnl.user.time_zone_iana) || 'America/New_York';
  const today = localDay(now, zone);
  const calendars = calendarsFrom(values);
  const twelve = String(values.time_format || '').startsWith('12');
  const includePast = yes(values.include_past, true), showTime = yes(values.show_time, true);
  const show = { description: yes(values.show_description, true), mode: yes(values.show_mode, true),
                 location: yes(values.show_location, true) };
  const sources = calendars.length > 1 ? calendars.map((_, index) => input[`IDX_${index}`]) : [input];
  const fill = yes(values.fill_screen, false);
  const failed = [], occurrences = [], coming = {};
  // An event of a coming day (only with "Fill the screen" on).
  const addComing = (day, kind, sort, item) => {
    if (!fill || day <= today) return;
    coming[day] = coming[day] || { all_day: [], events: [] };
    coming[day][kind].push({ sort, item });
  };
  calendars.forEach((calendar, index) => {
    const source = sources[index];
    if (!source || !Array.isArray(source.ical)) {
      failed.push(calendar);
      return;
    }
    for (const event of source.ical) {
      if (String(event.STATUS || '').toUpperCase() === 'CANCELLED' || !event.DTSTART) continue;
      const item = { t: short(event.SUMMARY || 'Busy', MAX_TITLE), c: calendar };
      const mode = meetingMode(event);
      if (show.mode && mode) item.m = mode;
      if (show.description) { const description = note(event.DESCRIPTION); if (description) item.d = description; }
      if (show.location && event.LOCATION) item.l = short(event.LOCATION, MAX_PLACE);
      // The small text beside the title: the calendar (when there are several), online or in person, notes, place.
      item.n = [calendars.length > 1 ? calendar : '', item.m, item.d, item.l].filter(Boolean).join(' · ');
      if (event.all_day) {
        // The date as written (the parser keeps an all-day date at midnight); DTEND is the day after the last.
        const first = String(event.DTSTART).slice(0, 10), after = String(event.DTEND || '').slice(0, 10) || first;
        if (first <= today && (today < after || first === after && first === today)) {
          occurrences.push({ allDay: true, sort: 0, item });
        }
        for (const day of datesBetween(first > today ? first : today, after, COMING_DAYS)) addComing(day, 'all_day', 0, item);
        continue;
      }
      const start = new Date(event.DTSTART), end = new Date(event.DTEND || event.DTSTART);
      if (Number.isNaN(start.getTime())) continue;
      const lastDay = localDay(end > start ? new Date(end.getTime() - 1) : start, zone);
      if (localDay(start, zone) > today) {
        const day = localDay(start, zone);
        addComing(day, 'events', start.getTime(), { ...item, ps: showTime ? pill(start, zone, twelve) : '',
          pe: !showTime || end <= start ? '' : lastDay > day ? '…' : pill(end, zone, twelve) });
        continue;
      }
      if (lastDay < today) continue;
      occurrences.push({ allDay: false, sort: start.getTime(), start, end, item });
    }
  });
  occurrences.sort((a, b) => (a.allDay === b.allDay ? 0 : a.allDay ? -1 : 1) || a.sort - b.sort
    || a.item.t.toLowerCase().localeCompare(b.item.t.toLowerCase()));
  const allDay = [], timed = [];
  let nextMarked = false;
  for (const occurrence of occurrences) {
    const { item } = occurrence;
    if (occurrence.allDay) {
      allDay.push(item);
      continue;
    }
    const { start, end } = occurrence;
    const startDay = localDay(start, zone), endDay = localDay(end, zone);
    item.s = startDay === today ? clock(start, zone) : 'Earlier';
    item.e = endDay === today ? clock(end, zone) : (end > start ? 'Later' : '');
    if (startDay < today) item.span = 'until';
    else if (endDay > today) item.span = 'from';
    item.r = timeRange(start, end, today, zone);
    item.ps = !showTime ? '' : startDay < today ? '…' : pill(start, zone, twelve);
    item.pe = !showTime ? '' : endDay > today ? '…' : (end > start ? pill(end, zone, twelve) : '');
    if ((end <= now && end > start) || (end.getTime() === start.getTime() && start < now)) item.st = 'past';
    else if (start <= now && now < end) item.st = 'now';
    else if (!nextMarked) { item.st = 'next'; nextMarked = true; }
    else item.st = 'later';
    if (item.st === 'past' && !includePast) continue;
    timed.push(item);
  }
  const days = [];
  let rows = 0;
  for (const day of Object.keys(coming).sort()) {
    if (rows >= MAX_COMING) break;
    const inOrder = (list) => list.sort((a, b) => a.sort - b.sort || a.item.t.toLowerCase().localeCompare(b.item.t.toLowerCase())).map((x) => x.item);
    days.push({ heading: dayHeading(day), all_day: inOrder(coming[day].all_day), events: inOrder(coming[day].events) });
    rows += coming[day].all_day.length + coming[day].events.length;
  }
  const events = timed.slice(0, MAX_EVENTS);
  const date = parts(now, zone, { weekday: 'long', month: 'long', day: 'numeric' });
  const brief = parts(now, zone, { weekday: 'short', month: 'short', day: 'numeric' });
  return {
    title: String(values.title || '').trim() || 'Calendar',
    date: `${date.weekday}, ${date.month} ${date.day}`, weekday: date.weekday,
    short_date: `${brief.weekday} ${brief.month} ${brief.day}`, heading: `${brief.weekday}, ${brief.month} ${brief.day}`,
    updated: twelve ? clock(now, zone) : pill(now, zone, false),
    all_day: allDay.slice(0, MAX_EVENTS), events, count: events.length + allDay.length,
    left: events.filter((item) => item.st !== 'past').length,
    upcoming: events.find((item) => item.st === 'now' || item.st === 'next') || null,
    calendars, failed, fill, days, show_time: showTime, split_times: yes(values.split_times, false),
    hide_title_bar: !yes(values.show_title_bar, true),
  };
}

// LaraPaper calls run(input); the second argument is only for the tests (a fixed "now").
function run(input, now) {
  return agenda(input || {}, now instanceof Date ? now : new Date());
}

if (typeof module !== 'undefined') module.exports = { run };
