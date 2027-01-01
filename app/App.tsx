import { StatusBar } from 'expo-status-bar';
import { useState } from 'react';
import { ActivityIndicator, KeyboardAvoidingView, Pressable, ScrollView, Text, TextInput, View } from 'react-native';

import { api, ApiError, Challenge, DEFAULT_SERVER, Me, Metrics } from './api';
import { FaceCapture, Result } from './FaceCapture';
import { s } from './styles';

type Path = '/enroll' | '/check-in' | '/check-out';
const TITLES: Record<Path, string> = { '/enroll': 'Register face', '/check-in': 'Check in', '/check-out': 'Check out' };

export default function App() {
  const [server, setServer] = useState(DEFAULT_SERVER);
  const [token, setToken] = useState('');
  const [me, setMe] = useState<Me>();
  const [capture, setCapture] = useState<Path>();
  const [result, setResult] = useState<Result>();

  const logOut = () => {
    setToken('');
    setMe(undefined);
    setResult(undefined);
  };

  async function loadMe(t: string) {
    setMe(await api<Me>(server, '/me', t));
    setToken(t);
  }

  async function finish(r: Result) {
    setCapture(undefined);
    setResult(r);
    await loadMe(token).catch((e) => {
      if (e instanceof ApiError && e.status === 401) logOut();
    });
  }

  return (
    <View style={s.fill}>
      <StatusBar style="dark" />
      {!me ? (
        <Login server={server} setServer={setServer} onToken={loadMe} />
      ) : capture ? (
        <FaceCapture
          title={TITLES[capture]}
          getChallenge={() => api<Challenge>(server, '/challenge', token, undefined, 'POST')}
          submit={(challenge_id, frames) =>
            api<{ message: string; metrics: Metrics }>(server, capture, token, { challenge_id, frames })
          }
          onDone={finish}
          onCancel={() => setCapture(undefined)}
        />
      ) : (
        <Home me={me} result={result} onLogOut={logOut} onStart={(path) => { setResult(undefined); setCapture(path); }} />
      )}
    </View>
  );
}

function Login({ server, setServer, onToken }: { server: string; setServer: (v: string) => void; onToken: (t: string) => Promise<void> }) {
  const [isSignup, setIsSignup] = useState(false);
  const [name, setName] = useState('');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');

  async function submit() {
    setBusy(true);
    setError('');
    try {
      const body = isSignup ? { name, email, password } : { email, password };
      await onToken((await api<{ token: string }>(server, isSignup ? '/signup' : '/login', '', body)).token);
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
      setBusy(false);
    }
  }

  const title = isSignup ? 'Sign up' : 'Log in';
  return (
    <KeyboardAvoidingView style={s.fill} behavior="padding">
      <ScrollView contentContainerStyle={s.screen} keyboardShouldPersistTaps="handled">
        <Text style={s.h1}>{title}</Text>
        {isSignup && (
          <>
            <Text style={s.label}>Name</Text>
            <TextInput style={s.input} value={name} onChangeText={setName} accessibilityLabel="Name" autoComplete="name" />
          </>
        )}
        <Text style={s.label}>Email</Text>
        <TextInput style={s.input} value={email} onChangeText={setEmail} accessibilityLabel="Email" autoCapitalize="none" keyboardType="email-address" autoComplete="email" />
        <Text style={s.label}>Password (6 characters or more)</Text>
        <TextInput style={s.input} value={password} onChangeText={setPassword} accessibilityLabel="Password" secureTextEntry autoCapitalize="none" />
        {!!error && <Text style={s.error} accessibilityRole="alert">{error}</Text>}
        <Pressable style={[s.button, busy && s.disabled]} disabled={busy} onPress={submit} accessibilityRole="button">
          {busy ? <ActivityIndicator color="#fff" /> : <Text style={s.buttonText}>{title}</Text>}
        </Pressable>
        <Pressable onPress={() => { setIsSignup(!isSignup); setError(''); }} accessibilityRole="button">
          <Text style={s.link}>{isSignup ? 'I have an account' : 'Create an account'}</Text>
        </Pressable>
        <Text style={s.label}>Server address</Text>
        <TextInput style={s.input} value={server} onChangeText={setServer} accessibilityLabel="Server address" autoCapitalize="none" autoCorrect={false} keyboardType="url" />
        <Text style={s.small}>This is your Mac on the Wi-Fi network. Example: http://192.168.1.5:8000</Text>
      </ScrollView>
    </KeyboardAvoidingView>
  );
}

function Home({ me, result, onStart, onLogOut }: { me: Me; result?: Result; onStart: (path: Path) => void; onLogOut: () => void }) {
  const next: Path = !me.enrolled ? '/enroll' : me.checked_in ? '/check-out' : '/check-in';
  return (
    <ScrollView contentContainerStyle={s.screen}>
      <Text style={s.h1}>Hello, {me.name}</Text>
      <Text style={s.text}>
        {!me.enrolled ? 'Register your face one time before you check in.' : me.checked_in ? 'You are checked in.' : 'You are checked out.'}
      </Text>
      {result && (
        <View style={[s.result, result.ok ? s.pass : s.fail]} accessibilityRole="alert">
          <Text style={s.resultTitle}>{result.title}</Text>
          <Text style={s.resultText}>{result.message}</Text>
          {Object.entries(result.metrics ?? {}).map(([key, value]) => (
            <Text key={key} style={s.resultText}>{key}: {value ?? 'none'}</Text>
          ))}
        </View>
      )}
      <Pressable style={s.button} onPress={() => onStart(next)} accessibilityRole="button">
        <Text style={s.buttonText}>{TITLES[next]}</Text>
      </Pressable>
      {me.logs.length > 0 && <Text style={s.label}>Last records</Text>}
      {me.logs.map((log) => (
        <Text key={log.at + log.kind} style={s.text}>
          {log.kind === 'in' ? 'Check in' : 'Check out'}: {new Date(log.at).toLocaleString()}
        </Text>
      ))}
      <Pressable onPress={onLogOut} accessibilityRole="button">
        <Text style={s.link}>Log out</Text>
      </Pressable>
    </ScrollView>
  );
}
