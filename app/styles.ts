import { StyleSheet } from 'react-native';

export const s = StyleSheet.create({
  fill: { flex: 1 },
  center: { justifyContent: 'center' },
  screen: { flexGrow: 1, flexShrink: 1, backgroundColor: '#fff', padding: 24, paddingTop: 56, gap: 14 },
  h1: { fontSize: 26, fontWeight: '700', color: '#111' },
  text: { fontSize: 16, color: '#333' },
  small: { fontSize: 13, color: '#555' },
  label: { fontSize: 14, fontWeight: '600', color: '#333' },
  input: { borderWidth: 1, borderColor: '#888', borderRadius: 8, padding: 12, fontSize: 16, color: '#111' },
  button: { backgroundColor: '#1d4ed8', borderRadius: 8, padding: 16, alignItems: 'center' },
  buttonText: { color: '#fff', fontSize: 17, fontWeight: '600' },
  disabled: { opacity: 0.4 },
  link: { color: '#1d4ed8', fontSize: 16, textAlign: 'center', padding: 10 },
  error: { color: '#b91c1c', fontSize: 15 },
  result: { borderRadius: 10, padding: 16, gap: 6 },
  pass: { backgroundColor: '#15803d' },
  fail: { backgroundColor: '#b91c1c' },
  resultTitle: { color: '#fff', fontSize: 24, fontWeight: '800' },
  resultText: { color: '#fff', fontSize: 15 },
  cameraBox: { flex: 1, borderRadius: 16, overflow: 'hidden', backgroundColor: '#000' },
  oval: {
    position: 'absolute', alignSelf: 'center', top: '12%', width: '66%', height: '70%',
    borderWidth: 3, borderColor: '#fff', borderRadius: 999,
  },
  prompt: { fontSize: 22, fontWeight: '700', textAlign: 'center', color: '#111', minHeight: 58 },
});
