import { CameraView, useCameraPermissions } from 'expo-camera';
import { useEffect, useRef, useState } from 'react';
import { ActivityIndicator, Pressable, Text, Vibration, View } from 'react-native';

import { ApiError, Challenge, Metrics } from './api';
import { s } from './styles';

export type Result = { ok: boolean; title: string; message: string; metrics?: Metrics };
type Props = {
  title: string;
  getChallenge: () => Promise<Challenge>;
  submit: (challengeId: string, frames: string[]) => Promise<{ message: string; metrics: Metrics }>;
  onDone: (result: Result) => void;
  onCancel: () => void;
};

const wait = (ms: number) => new Promise((done) => setTimeout(done, ms));

/** Smallest 4:3 photo that is big enough. The anti-spoof models were trained on 4:3 photos. */
function pickSize(sizes: string[]) {
  return sizes
    .map((size) => ({ size, px: size.split('x').map(Number).sort((a, b) => b - a) }))
    .filter(({ px: [long, short] }) => long >= 960 && Math.abs(long / short - 4 / 3) < 0.02)
    .sort((a, b) => a.px[0] - b.px[0])[0]?.size;
}

export function FaceCapture({ title, getChallenge, submit, onDone, onCancel }: Props) {
  const camera = useRef<CameraView>(null);
  const mounted = useRef(true);
  const [permission, requestPermission] = useCameraPermissions();
  const [pictureSize, setPictureSize] = useState<string>();
  const [ready, setReady] = useState(false);
  const [facing, setFacing] = useState<'front' | 'back'>('front');
  const [busy, setBusy] = useState(false);
  const [prompt, setPrompt] = useState('Hold the phone at eye level. Put your face in the oval.');

  useEffect(() => {
    mounted.current = true;
    return () => {
      mounted.current = false;
    };
  }, []);

  async function onCameraReady() {
    const sizes = await camera.current?.getAvailablePictureSizesAsync().catch(() => []);
    const best = pickSize(sizes ?? []);
    if (best) setPictureSize(best);
    setReady(true);
  }

  function switchCamera() {
    // Do not remount CameraView and do not drop `ready`: on Android a remount leaves a black screen, and
    // onCameraReady does not always fire a second time. Use the default photo size for the new camera.
    setPictureSize(undefined);
    setFacing(facing === 'front' ? 'back' : 'front');
  }

  async function run() {
    setBusy(true);
    const frames: string[] = [];
    // Each step shows a prompt, gives the person time to react, then takes photos.
    const step = async (text: string, delay: number, count: number) => {
      setPrompt(text);
      Vibration.vibrate(80);
      await wait(delay);
      for (let i = 0; i < count; i++) {
        if (!mounted.current || !camera.current) throw new ApiError('Cancelled.');
        const photo = await camera.current.takePictureAsync({ base64: true, quality: 0.8, shutterSound: false });
        if (!photo?.base64) throw new ApiError('The camera did not return a photo.');
        frames.push(photo.base64);
      }
    };
    try {
      const challenge = await getChallenge();
      await step('Look straight at the phone', 900, 3);
      await step(challenge.instruction, 1700, 3);
      await step('Look straight again, eyes open', 1100, 2);
      setPrompt('Checking your face…');
      const { message, metrics } = await submit(challenge.id, frames);
      if (mounted.current) onDone({ ok: true, title: 'PASS', message, metrics });
    } catch (e) {
      if (!mounted.current) return;
      const error = e instanceof ApiError ? e : new ApiError(String(e));
      onDone({ ok: false, title: error.code === 'spoof' ? 'SPOOF DETECTED' : 'FAIL', message: error.message, metrics: error.metrics });
    }
  }

  if (!permission) return <ActivityIndicator style={s.fill} />;
  if (!permission.granted)
    return (
      <View style={[s.screen, s.center]}>
        <Text style={s.text}>
          {permission.canAskAgain
            ? 'The app needs the camera to check your face.'
            : 'Camera access is off. Open Android Settings, then Apps, then Expo Go, and allow the camera.'}
        </Text>
        {permission.canAskAgain && (
          <Pressable style={s.button} onPress={requestPermission} accessibilityRole="button">
            <Text style={s.buttonText}>Allow camera</Text>
          </Pressable>
        )}
        <Pressable onPress={onCancel} accessibilityRole="button">
          <Text style={s.link}>Back</Text>
        </Pressable>
      </View>
    );

  return (
    <View style={s.screen}>
      <Text style={s.h1}>{title}</Text>
      <View style={s.cameraBox}>
        <CameraView
          ref={camera}
          style={s.fill}
          facing={facing}
          mirror={false}
          animateShutter={false}
          ratio="4:3"
          pictureSize={pictureSize}
          onCameraReady={onCameraReady}
          onMountError={(e) => onDone({ ok: false, title: 'FAIL', message: `Camera error: ${e.message}` })}
        />
        <View style={s.oval} pointerEvents="none" />
      </View>
      <Text style={s.prompt} accessibilityLiveRegion="assertive">{prompt}</Text>
      {busy ? (
        <ActivityIndicator size="large" />
      ) : (
        <>
          <Pressable style={[s.button, !ready && s.disabled]} disabled={!ready} onPress={run} accessibilityRole="button">
            <Text style={s.buttonText}>Start</Text>
          </Pressable>
          <Pressable disabled={!ready} onPress={switchCamera} accessibilityRole="button">
            <Text style={s.link}>Use {facing === 'front' ? 'back' : 'front'} camera</Text>
          </Pressable>
        </>
      )}
      <Pressable onPress={onCancel} accessibilityRole="button">
        <Text style={s.link}>Cancel</Text>
      </Pressable>
    </View>
  );
}
