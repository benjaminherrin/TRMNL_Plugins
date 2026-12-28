// Calendar: the agenda from the calendar links in the plugin's settings, as the layouts show it (listed at the top of
// shared.liquid).
//
// LaraPaper polls the links and reads each calendar with its iCal parser: every occurrence from a week back to 45 days ahead,
// repeating, moved and cancelled ones included, DTSTART and DTEND with their UTC offset. One link gives {ical: [...]}, several
// {IDX_0: {ical: [...]}, IDX_1: ...} in the links' order, and a link that failed {error: ...}. Times are shown in the
// LaraPaper user's time zone.

const MAX_EVENTS = 40, MAX_COMING = 120, COMING_DAYS = 45, MAX_TITLE = 90, MAX_PLACE = 160, MAX_DETAILS = 1000;

// A setting that is yes or no; `fallback` when it was never saved.
const yes = (value, fallback) => (value == null || value === '' ? fallback : !['no', 'false', '0'].includes(String(value).toLowerCase()));

// Making a formatter takes far longer than using it, and a calendar may have thousands of events: one of each kind is kept.
const formatters = {};
function parts(moment, zone, options) {
  const formatter = formatters[JSON.stringify([zone, options])] ??= new Intl.DateTimeFormat('en-US', { timeZone: zone, ...options });
  return Object.fromEntries(formatter.formatToParts(moment).map((p) => [p.type, p.value]));
}

// Days are YYYY-MM-DD, which sorts and compares as text.
function localDay(moment, zone) {
  const p = parts(moment, zone, { year: 'numeric', month: '2-digit', day: '2-digit' });
  return `${p.year}-${p.month}-${p.day}`;
}

const addDays = (day, days) => new Date(Date.parse(day) + days * 864e5).toISOString().slice(0, 10);

// "Tue, Dec 22"
function heading(day) {
  const p = parts(Date.parse(day), 'UTC', { weekday: 'short', month: 'short', day: 'numeric' });
  return `${p.weekday}, ${p.month} ${p.day}`;
}

// 24-hour 09:30, or 12-hour 9:30a (9:30 am when `long`).
function clock(moment, zone, twelve, long = false) {
  const p = parts(moment, zone, twelve ? { hour: 'numeric', minute: '2-digit', hour12: true } : { hour: '2-digit', minute: '2-digit', hourCycle: 'h23' });
  const half = twelve ? p.dayPeriod.toLowerCase() : '';
  return `${p.hour}:${p.minute}${long && half ? ` ${half}` : half.charAt(0)}`;
}

const cut = (text, limit) => (text.length <= limit ? text : `${text.slice(0, limit - 1).trimEnd()}…`);
const short = (text, limit) => cut(String(text || '').split(/\s+/).filter(Boolean).join(' '), limit);

// What Teams, Google Meet and Zoom add to a description: a block between two equal rules (or up to the end), or all from Zoom's
// first line on; and single lines of the same kind, rules and links.
const INVITATION = /^(_{10,})\s*Microsoft Teams[^]*?(^\1|(?![^]))|^(-::~[~:-]*)[^]*?(^\3|(?![^]))|^.*inviting you to a scheduled Zoom meeting[^]*/gm;
const INVITATION_LINE = /^(https?:|_{3,}|-{3,}|Microsoft Teams|Join (Microsoft|Zoom|with Google|on your|the meeting|meeting|conversation)|Meeting ID|Passcode)/i;

// A description's lines, without HTML tags, links in angle brackets (Outlook) and invitations.
function noteLines(text) {
  return String(text || '').replace(/<br\s*\/?>|<\/(p|div|li)>/gi, '\n')
    .replace(/<(\/?[a-z][a-z0-9]*(\s[^>]*)?\/?|https?:[^>]*)>/gi, '').replace(INVITATION, '\n')
    .split(/\r?\n/).map((line) => short(line, MAX_DETAILS)).filter((line) => line && !INVITATION_LINE.test(line));
}

// Online when the event has a URL, or a meeting link in its place or notes; in person when it has a place.
const ONLINE = /(teams\.microsoft\.com|teams\.live\.com|zoom\.us|meet\.google\.com|webex\.com|facetime\.apple\.com|gotomeeting\.com|whereby\.com|chime\.aws)|^(Microsoft Teams|Zoom|Google Meet|FaceTime|Webex)\b/i;
function meetingMode({ URL, LOCATION, DESCRIPTION }) {
  if (String(URL || '').trim() || ONLINE.test(LOCATION || '') || ONLINE.test(DESCRIPTION || '')) return 'Online';
  return String(LOCATION || '').trim() ? 'In person' : '';
}

// An all-day event's first and last day, as written: DTEND is the day after the last one.
function datesOf({ DTSTART, DTEND }) {
  const first = String(DTSTART).slice(0, 10), after = String(DTEND || '').slice(0, 10);
  return [first, after > first ? addDays(after, -1) : first];
}

// The calendars' names in the order LaraPaper polled them: one a line in the links field, blank lines left out, the first
// link with the first name.
function calendarsFrom(values) {
  const lines = (text) => String(text || '').split(/\r?\n/).map((line) => line.trim()).filter(Boolean);
  const names = lines(values.calendar_names);
  return lines(values.ics_urls).map((_, index) => names[index] || `Calendar ${index + 1}`);
}

// LaraPaper calls run(input); the tests also give the time.
function run(input, moment = new Date()) {
  const { plugin_settings: settings, user } = input.trmnl;
  const values = settings.custom_fields_values, zone = user?.time_zone_iana || 'UTC';
  const now = +moment, today = localDay(now, zone), twoDays = values.show_days === '2';
  const lastDay = addDays(today, twoDays ? 1 : values.show_days === 'fill' ? COMING_DAYS : 0);
  const calendars = calendarsFrom(values), failed = [];
  const twelve = String(values.time_format || '').startsWith('12');
  const detailLines = { 1: 1, 2: 2, all: Infinity }[values.detail_lines] ?? 0, showTime = yes(values.show_time, true);
  const pastEvents = { 1: 1, 2: 2, 3: 3, today: Infinity, '24h': Infinity }[values.past_events] ?? 0;
  const showMode = yes(values.show_mode, true), showPlace = yes(values.show_location, true);

  // Each day's events, as {start, end, item}: item is what the layouts show.
  const agenda = { [today]: { all_day: [], events: [] } };
  const add = (day, kind, event) => (agenda[day] ??= { all_day: [], events: [] })[kind].push(event);
  calendars.forEach((calendar, index) => {
    const source = calendars.length > 1 ? input[`IDX_${index}`] : input;
    if (!Array.isArray(source?.ical)) { failed.push(calendar); return; }
    for (const event of source.ical) {
      if (String(event.STATUS || '').toUpperCase() === 'CANCELLED' || !event.DTSTART) continue;
      const start = Date.parse(event.DTSTART), end = Math.max(start, Date.parse(event.DTEND) || 0);
      if (Number.isNaN(start)) continue;
      // Its first and last day; an event that ends at midnight ends on the day before.
      const [from, to] = event.all_day ? datesOf(event) : [localDay(start, zone), localDay(end > start ? end - 1 : start, zone)];
      const yesterdays = values.past_events === '24h' && !event.all_day && to < today && end > now - 864e5;  // listed first under today
      if ((to < today && !yesterdays) || from > lastDay) continue;
      const item = { t: short(event.SUMMARY || 'Busy', MAX_TITLE), p: showPlace ? short(event.LOCATION, MAX_PLACE) : '',
        n: [yesterdays && 'Yesterday', calendars.length > 1 && calendar, showMode && meetingMode(event)].filter(Boolean).join(' · '),
        d: detailLines ? cut(noteLines(event.DESCRIPTION).slice(0, detailLines).join('\n'), MAX_DETAILS) : '' };
      let day = from > today ? from : today;
      if (event.all_day) {
        for (; day <= to && day <= lastDay; day = addDays(day, 1)) add(day, 'all_day', { start: 0, item });
        continue;
      }
      // Listed once, on its first day from today on; … stands for a start or an end on another day.
      item.ps = showTime ? (from < (yesterdays ? to : day) ? '…' : clock(start, zone, twelve)) : '';
      item.pe = showTime && end > start ? (to > day ? '…' : clock(end, zone, twelve)) : '';
      add(day, 'events', { start, end, item });
    }
  });
  if (twoDays && failed.length < calendars.length) agenda[lastDay] ??= { all_day: [], events: [] };  // tomorrow, also without events
  for (const { all_day, events } of Object.values(agenda)) {
    for (const list of [all_day, events]) list.sort((a, b) => a.start - b.start || a.item.t.toLowerCase().localeCompare(b.item.t.toLowerCase()));
  }

  const items = (list) => list.map(({ item }) => item).slice(0, MAX_EVENTS);
  let next = 'next';
  for (const { start, end, item } of agenda[today].events) {
    if (end <= now && start < now) item.st = 'past';
    else if (start <= now) item.st = 'now';
    else { item.st = next; next = 'later'; }
  }
  const allDay = items(agenda[today].all_day), timed = agenda[today].events;
  const past = timed.filter(({ item }) => item.st === 'past').sort((a, b) => b.end - a.end || b.start - a.start).slice(0, pastEvents);  // the last to end
  const events = items(timed.filter((event) => event.item.st !== 'past' || past.includes(event)));

  const days = [];
  let rows = 0;
  for (const day of Object.keys(agenda).sort()) {
    if (day === today || rows >= MAX_COMING) continue;
    days.push({ heading: heading(day), all_day: items(agenda[day].all_day), events: items(agenda[day].events) });
    rows += agenda[day].all_day.length + agenda[day].events.length;
  }
  return {
    title: String(values.title || '').trim() || 'Calendar', heading: heading(today), short_date: heading(today).replace(',', ''),
    updated: clock(now, zone, twelve, true), calendars, failed, all_day: allDay, events, days, two_days: twoDays, more_days: lastDay > today,
    // What to say when nothing is left today.
    done: calendars.length && failed.length === calendars.length ? 'No calendar could be read' : timed.some(({ item }) => item.st !== 'past') ? ''
      : timed.length ? 'Nothing else today' : allDay.length ? '' : 'No events today',
    detail_lines: detailLines === Infinity ? 'all' : detailLines, show_time: showTime, split_times: yes(values.split_times, false), hide_title_bar: !yes(values.show_title_bar, true),
  };
}
