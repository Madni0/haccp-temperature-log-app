// TempCheck mobile app (React Native / Expo): kitchen staff log HACCP temperatures.
// Works on iOS, Android and web (expo export -p web). Sample data is fictional.
import { useCallback, useEffect, useState } from 'react';
import { Platform, Pressable, SafeAreaView, ScrollView, StyleSheet, Text, TextInput, View } from 'react-native';
import { StatusBar } from 'expo-status-bar';

// On web the app is served by the API itself; on a phone set EXPO_PUBLIC_API_URL.
const API = process.env.EXPO_PUBLIC_API_URL || (Platform.OS === 'web' ? '' : 'http://localhost:8000');
const STAFF = ['Maria', 'Jamal', 'Priya'];
const hhmm = (iso) => (iso ? iso.slice(11, 16) : '');
const limitText = (u) => (u.max !== null ? `max ${u.max}°F` : `min ${u.min}°F`);

export default function App() {
  const [data, setData] = useState(null);
  const [actions, setActions] = useState([]);
  const [staff, setStaff] = useState('Maria');
  const [screen, setScreen] = useState({ name: 'home' });
  const [value, setValue] = useState('');
  const [picked, setPicked] = useState(null);
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    const d = await (await fetch(`${API}/api/today`)).json();
    setData(d);
  }, []);

  useEffect(() => {
    load();
    fetch(`${API}/api/units`).then((r) => r.json()).then((u) => setActions(u.actions));
  }, [load]);

  async function saveReading() {
    const unit = screen.unit;
    setBusy(true);
    const res = await fetch(`${API}/api/readings`, {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ unit_id: unit.id, value: parseFloat(value), staff }),
    });
    const r = await res.json();
    setBusy(false);
    setValue('');
    await load();
    if (r.status === 'out_of_range' && r.alert_id) {
      setPicked(null);
      setScreen({ name: 'alert', unit, reading: r });
    } else {
      setScreen({ name: 'home', toast: `${unit.name}: ${r.value}°F saved${r.status === 'ok' ? ' · within limit' : ''}` });
    }
  }

  async function saveAction() {
    const { reading, unit } = screen;
    setBusy(true);
    const res = await fetch(`${API}/api/alerts/${reading.alert_id}/action`, {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ action: picked, staff }),
    });
    const a = await res.json();
    setBusy(false);
    await load();
    setScreen({ name: 'home', toast: `Action saved · re-check ${unit.name} at ${hhmm(a.recheck_due)}` });
  }

  if (!data) return <SafeAreaView style={s.wrap}><Text style={s.muted}>Loading…</Text></SafeAreaView>;

  if (screen.name === 'entry') {
    const u = screen.unit;
    const ok = value !== '' && !isNaN(parseFloat(value));
    return (
      <SafeAreaView style={s.wrap}>
        <View style={s.topbar}>
          <Pressable onPress={() => setScreen({ name: 'home' })}><Text style={s.back}>‹ Back</Text></Pressable>
        </View>
        <View style={s.pad}>
          <Text style={s.h1}>{u.name}</Text>
          <Text style={s.muted}>Safe limit: {limitText(u)} · logged by {staff}</Text>
          <View style={s.entryBox}>
            <TextInput testID="temp-input" style={s.entryInput} value={value} onChangeText={setValue}
              keyboardType="decimal-pad" placeholder="0.0" placeholderTextColor="#b8c2cc" autoFocus />
            <Text style={s.entryUnit}>°F</Text>
          </View>
          <Pressable testID="save-reading" disabled={!ok || busy} onPress={saveReading}
            style={[s.btn, (!ok || busy) && s.btnOff]}>
            <Text style={s.btnText}>{busy ? 'Saving…' : 'Save reading'}</Text>
          </Pressable>
        </View>
      </SafeAreaView>
    );
  }

  if (screen.name === 'alert') {
    const { unit, reading } = screen;
    return (
      <SafeAreaView style={[s.wrap, { backgroundColor: '#fff5f4' }]}>
        <ScrollView contentContainerStyle={s.pad}>
          <View style={s.alertCard}>
            <Text style={s.alertTag}>OUT OF RANGE</Text>
            <Text style={s.alertTemp}>{reading.value}°F</Text>
            <Text style={s.alertText}>{unit.name} · limit {limitText(unit)}</Text>
            <Text style={s.alertSmall}>Manager alerted at {hhmm(reading.at)}</Text>
          </View>
          <Text style={s.h2}>What did you do?</Text>
          {actions.map((a) => (
            <Pressable key={a} testID={`action-${a}`} onPress={() => setPicked(a)}
              style={[s.choice, picked === a && s.choiceOn]}>
              <Text style={[s.choiceText, picked === a && { color: '#fff' }]}>{a}</Text>
            </Pressable>
          ))}
          <Pressable testID="save-action" disabled={!picked || busy} onPress={saveAction}
            style={[s.btn, { backgroundColor: '#c8322b', marginTop: 14 }, (!picked || busy) && s.btnOff]}>
            <Text style={s.btnText}>Save corrective action</Text>
          </Pressable>
        </ScrollView>
      </SafeAreaView>
    );
  }

  return (
    <SafeAreaView style={s.wrap}>
      <StatusBar style="dark" />
      <ScrollView contentContainerStyle={s.pad}>
        <Text style={s.brand}>TempCheck</Text>
        <Text style={s.muted}>{data.business}</Text>
        <View style={s.staffRow}>
          {STAFF.map((n) => (
            <Pressable key={n} onPress={() => setStaff(n)} style={[s.staff, staff === n && s.staffOn]}>
              <Text style={[s.staffText, staff === n && { color: '#fff' }]}>{n}</Text>
            </Pressable>
          ))}
        </View>
        <View style={s.progress}>
          <Text style={s.progressText}>{data.checks_done} of {data.checks_total} checks done today</Text>
          <View style={s.bar}><View style={[s.barFill, { width: `${(100 * data.checks_done) / data.checks_total}%` }]} /></View>
        </View>
        {screen.toast ? <View style={s.toast}><Text style={s.toastText}>{screen.toast}</Text></View> : null}
        {data.units.map((u) => {
          const L = u.latest, A = u.alert;
          let badge = <Text style={[s.badge, s.badgeDue]}>Due</Text>;
          let sub = `Limit ${limitText(u)}`;
          if (L) { badge = <Text style={[s.badge, s.badgeOk]}>{L.value}°F ✓</Text>; sub = `${L.staff} · ${hhmm(L.created_at)} · ${limitText(u)}`; }
          if (A && A.state === 'open') { badge = <Text style={[s.badge, s.badgeBad]}>{L.value}°F !</Text>; sub = 'Corrective action needed'; }
          if (A && A.state === 'action_taken') { badge = <Text style={[s.badge, s.badgeWarn]}>Re-check {hhmm(A.recheck_due)}</Text>; sub = A.action; }
          return (
            <Pressable key={u.id} testID={`unit-${u.id}`} style={s.unit}
              onPress={() => { setValue(''); setScreen({ name: 'entry', unit: u }); }}>
              <View style={{ flex: 1 }}>
                <Text style={s.unitName}>{u.name}</Text>
                <Text style={s.unitSub} numberOfLines={1}>{sub}</Text>
              </View>
              {badge}
            </Pressable>
          );
        })}
        <Text style={s.footer}>Demo app · fictional sample data</Text>
      </ScrollView>
    </SafeAreaView>
  );
}

const s = StyleSheet.create({
  wrap: { flex: 1, backgroundColor: '#f4f6f9' },
  pad: { padding: 18 },
  topbar: { paddingHorizontal: 18, paddingTop: 14 },
  back: { color: '#0f5b8c', fontSize: 16, fontWeight: '600' },
  brand: { fontSize: 26, fontWeight: '800', color: '#0f5b8c' },
  muted: { color: '#5d6b78', fontSize: 14, marginTop: 2 },
  h1: { fontSize: 26, fontWeight: '800', color: '#14202b', marginTop: 10 },
  h2: { fontSize: 17, fontWeight: '700', color: '#14202b', marginTop: 18, marginBottom: 8 },
  staffRow: { flexDirection: 'row', gap: 8, marginTop: 14 },
  staff: { paddingVertical: 7, paddingHorizontal: 14, borderRadius: 999, backgroundColor: '#fff', borderWidth: 1, borderColor: '#dde3ea' },
  staffOn: { backgroundColor: '#0f5b8c', borderColor: '#0f5b8c' },
  staffText: { color: '#14202b', fontWeight: '600' },
  progress: { marginTop: 14, backgroundColor: '#fff', borderRadius: 14, padding: 12, borderWidth: 1, borderColor: '#e3e8ee' },
  progressText: { fontWeight: '700', color: '#14202b' },
  bar: { height: 8, backgroundColor: '#e8edf2', borderRadius: 4, marginTop: 8, overflow: 'hidden' },
  barFill: { height: 8, backgroundColor: '#11845b' },
  toast: { marginTop: 12, backgroundColor: '#e6f6ef', borderRadius: 12, padding: 11 },
  toastText: { color: '#0c6b49', fontWeight: '600' },
  unit: { flexDirection: 'row', alignItems: 'center', backgroundColor: '#fff', borderRadius: 14, padding: 14, marginTop: 10, borderWidth: 1, borderColor: '#e3e8ee' },
  unitName: { fontSize: 16, fontWeight: '700', color: '#14202b' },
  unitSub: { color: '#5d6b78', fontSize: 13, marginTop: 2 },
  badge: { fontWeight: '800', fontSize: 13, paddingVertical: 5, paddingHorizontal: 10, borderRadius: 999, overflow: 'hidden' },
  badgeDue: { backgroundColor: '#eef1f4', color: '#5d6b78' },
  badgeOk: { backgroundColor: '#e6f6ef', color: '#11845b' },
  badgeBad: { backgroundColor: '#c8322b', color: '#fff' },
  badgeWarn: { backgroundColor: '#ffe3b3', color: '#a35f00' },
  entryBox: { flexDirection: 'row', alignItems: 'flex-end', justifyContent: 'center', backgroundColor: '#fff', borderRadius: 18, marginTop: 22, paddingVertical: 18, borderWidth: 1, borderColor: '#e3e8ee' },
  entryInput: { fontSize: 64, fontWeight: '800', color: '#14202b', width: 200, textAlign: 'center', outlineStyle: 'none' },
  entryUnit: { fontSize: 30, fontWeight: '700', color: '#5d6b78', marginBottom: 14 },
  btn: { backgroundColor: '#0f5b8c', borderRadius: 14, paddingVertical: 16, alignItems: 'center', marginTop: 18 },
  btnOff: { opacity: 0.45 },
  btnText: { color: '#fff', fontSize: 17, fontWeight: '700' },
  alertCard: { backgroundColor: '#c8322b', borderRadius: 18, padding: 18, alignItems: 'center' },
  alertTag: { color: '#ffd9d6', fontWeight: '800', letterSpacing: 1 },
  alertTemp: { color: '#fff', fontSize: 54, fontWeight: '800', marginTop: 4 },
  alertText: { color: '#fff', fontSize: 16, fontWeight: '600' },
  alertSmall: { color: '#ffd9d6', marginTop: 6 },
  choice: { backgroundColor: '#fff', borderRadius: 12, padding: 13, marginTop: 8, borderWidth: 1, borderColor: '#f0cfcc' },
  choiceOn: { backgroundColor: '#c8322b', borderColor: '#c8322b' },
  choiceText: { color: '#14202b', fontWeight: '600', fontSize: 15 },
  footer: { textAlign: 'center', color: '#9aa6b2', fontSize: 12, marginTop: 18 },
});
