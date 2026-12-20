import { getApps, initializeApp, type FirebaseApp, type FirebaseOptions } from "firebase/app";
import { getAnalytics, isSupported, type Analytics } from "firebase/analytics";
import {
  applyActionCode,
  checkActionCode,
  confirmPasswordReset,
  createUserWithEmailAndPassword,
  getAuth,
  GoogleAuthProvider,
  onAuthStateChanged,
  sendPasswordResetEmail,
  signInWithEmailAndPassword,
  signInWithPopup,
  signOut,
  updateProfile,
  verifyPasswordResetCode,
  type Auth,
  type User,
} from "firebase/auth";
import {
  get,
  getDatabase,
  onValue,
  push,
  ref,
  remove,
  set,
  update,
  type Database,
  type Unsubscribe,
} from "firebase/database";

const readEnv = (value: string | undefined): string | undefined => {
  const trimmed = value?.trim();
  return trimmed ? trimmed : undefined;
};

export function getFirebaseConfig(
  env: Record<string, string | undefined> = import.meta.env,
): FirebaseOptions {
  return {
    apiKey: readEnv(env.VITE_FIREBASE_API_KEY),
    authDomain: readEnv(env.VITE_FIREBASE_AUTH_DOMAIN),
    databaseURL: readEnv(env.VITE_FIREBASE_DATABASE_URL),
    projectId: readEnv(env.VITE_FIREBASE_PROJECT_ID),
    storageBucket: readEnv(env.VITE_FIREBASE_STORAGE_BUCKET),
    messagingSenderId: readEnv(env.VITE_FIREBASE_MESSAGING_SENDER_ID),
    appId: readEnv(env.VITE_FIREBASE_APP_ID),
    measurementId: readEnv(env.VITE_FIREBASE_MEASUREMENT_ID),
  };
}

const firebaseConfig = getFirebaseConfig();

export const isFirebaseConfigured = Boolean(
  firebaseConfig.apiKey &&
    firebaseConfig.databaseURL &&
    firebaseConfig.projectId,
);

export const firebaseApp: FirebaseApp | null = isFirebaseConfigured
  ? getApps()[0] ?? initializeApp(firebaseConfig)
  : null;

export const rtdb: Database | null = firebaseApp
  ? getDatabase(firebaseApp)
  : null;

export const firebaseAuth: Auth | null = firebaseApp
  ? getAuth(firebaseApp)
  : null;

let analyticsPromise: Promise<Analytics | null> | null = null;

export function getFirebaseAnalytics(): Promise<Analytics | null> {
  if (
    !firebaseApp ||
    !firebaseConfig.measurementId ||
    typeof window === "undefined"
  ) {
    return Promise.resolve(null);
  }
  if (!analyticsPromise) {
    analyticsPromise = isSupported()
      .then((supported) => (supported ? getAnalytics(firebaseApp) : null))
      .catch(() => null);
  }
  return analyticsPromise;
}

function requireRtdb(): Database {
  if (!rtdb) {
    throw new Error(
      "Firebase Realtime Database is not configured. Set VITE_FIREBASE_* variables in .env.",
    );
  }
  return rtdb;
}

export async function readRtdbValue<T>(path: string): Promise<T | null> {
  const snapshot = await get(ref(requireRtdb(), path));
  return snapshot.exists() ? (snapshot.val() as T) : null;
}

export async function writeRtdbValue<T>(path: string, value: T): Promise<void> {
  await set(ref(requireRtdb(), path), value);
}

export async function updateRtdbValues(
  path: string,
  patch: Record<string, unknown>,
): Promise<void> {
  await update(ref(requireRtdb(), path), patch);
}

export async function pushRtdbValue<T>(
  path: string,
  value: T,
): Promise<string | null> {
  const newRef = await push(ref(requireRtdb(), path), value);
  return newRef.key;
}

export function subscribeRtdbValue<T>(
  path: string,
  onData: (value: T | null) => void,
  onError?: (error: Error) => void,
): Unsubscribe {
  return onValue(
    ref(requireRtdb(), path),
    (snapshot) => {
      onData(snapshot.exists() ? (snapshot.val() as T) : null);
    },
    (error) => {
      onError?.(error);
    },
  );
}

function requireAuth(): Auth {
  if (!firebaseAuth) {
    throw new Error(
      "Firebase Authentication is not configured. Set VITE_FIREBASE_* variables in .env.",
    );
  }
  return firebaseAuth;
}

export function subscribeAuthState(
  callback: (user: User | null) => void,
): () => void {
  if (!firebaseAuth) {
    callback(null);
    return () => {};
  }
  return onAuthStateChanged(firebaseAuth, callback);
}

export async function signInWithGoogle(): Promise<User> {
  const provider = new GoogleAuthProvider();
  const credential = await signInWithPopup(requireAuth(), provider);
  return credential.user;
}

export async function signInWithFirebase(
  email: string,
  password: string,
): Promise<User> {
  const credential = await signInWithEmailAndPassword(
    requireAuth(),
    email.trim(),
    password,
  );
  return credential.user;
}

export async function registerWithFirebase(
  name: string,
  email: string,
  password: string,
): Promise<User> {
  const credential = await createUserWithEmailAndPassword(
    requireAuth(),
    email.trim(),
    password,
  );
  if (name.trim()) {
    await updateProfile(credential.user, { displayName: name.trim() });
  }
  return credential.user;
}

export async function sendFirebasePasswordReset(email: string): Promise<void> {
  const continueUrl =
    typeof window !== "undefined" ? `${window.location.origin}/login` : undefined;
  await sendPasswordResetEmail(
    requireAuth(),
    email.trim(),
    continueUrl ? { url: continueUrl } : undefined,
  );
}

export async function verifyFirebasePasswordResetCode(
  oobCode: string,
): Promise<string> {
  return verifyPasswordResetCode(requireAuth(), oobCode.trim());
}

export async function confirmFirebasePasswordReset(
  oobCode: string,
  newPassword: string,
): Promise<void> {
  await confirmPasswordReset(requireAuth(), oobCode.trim(), newPassword);
}

export async function applyFirebaseActionCode(oobCode: string): Promise<void> {
  await applyActionCode(requireAuth(), oobCode.trim());
}

export async function checkFirebaseActionCodeEmail(
  oobCode: string,
): Promise<string> {
  const info = await checkActionCode(requireAuth(), oobCode.trim());
  return info.data.email ?? "";
}

export async function signOutFirebase(): Promise<void> {
  if (firebaseAuth) {
    await signOut(firebaseAuth);
  }
}

export interface UserRegisteredDevice {
  id: string;
  name: string;
  room: string;
  serialNumber: string;
  registeredAt?: string;
  shared?: boolean;
  sharedBy?: string;
}

export interface DeviceShareRecord {
  emailKey: string;
  email: string;
  invitedByUid: string;
  invitedByEmail: string;
  deviceName: string;
  room: string;
  sharedAt: string;
  acceptedByUid?: string;
}

export interface IncomingDeviceInvite {
  deviceId: string;
  deviceName: string;
  room: string;
  ownerUid: string;
  ownerEmail: string;
  sharedAt: string;
}

export function emailToRtdbKey(email: string): string {
  return encodeURIComponent(email.trim().toLowerCase()).replace(/\./g, "%2E");
}

export async function saveUserProfileInRtdb(
  uid: string,
  profile: { name: string; email: string },
): Promise<void> {
  if (!rtdb) return;
  await update(ref(rtdb, `users/${uid}/profile`), {
    ...profile,
    updatedAt: new Date().toISOString(),
  });
}

export interface DeviceOwnerRecord {
  uid: string;
  email?: string;
  boundAt?: string;
}

export async function checkDeviceBinding(
  serialNumber: string,
  currentUid?: string,
): Promise<{ bound: boolean; ownedByCurrentUser: boolean; ownerEmail?: string }> {
  if (!rtdb || !serialNumber) {
    return { bound: false, ownedByCurrentUser: false };
  }
  try {
    const snapshot = await Promise.race([
      get(ref(rtdb, `devices/${serialNumber}/owner`)),
      new Promise<null>((resolve) => setTimeout(() => resolve(null), 4000)),
    ]);
    if (!snapshot || !snapshot.exists()) {
      return { bound: false, ownedByCurrentUser: false };
    }
    const owner = snapshot.val() as DeviceOwnerRecord;
    return {
      bound: Boolean(owner?.uid),
      ownedByCurrentUser: Boolean(currentUid && owner?.uid === currentUid),
      ownerEmail: owner?.email,
    };
  } catch {
    return { bound: false, ownedByCurrentUser: false };
  }
}

export async function claimDeviceInRtdb(
  uid: string,
  email: string,
  device: UserRegisteredDevice,
): Promise<{ ok: true } | { ok: false; reason: string }> {
  if (!rtdb) return { ok: true };
  const binding = await checkDeviceBinding(device.id, uid);
  if (binding.bound && !binding.ownedByCurrentUser) {
    return {
      ok: false,
      reason: `Purifier ${device.id} is already bound to another account${binding.ownerEmail ? ` (${binding.ownerEmail})` : ""}.`,
    };
  }
  const now = new Date().toISOString();
  await update(ref(rtdb, `devices/${device.id}/owner`), {
    uid,
    email,
    boundAt: now,
  });
  await registerUserDeviceInRtdb(uid, {
    ...device,
    registeredAt: device.registeredAt ?? now,
  });
  return { ok: true };
}

export async function removeDeviceInRtdb(
  uid: string,
  deviceId: string,
  userEmail?: string,
): Promise<void> {
  if (!rtdb) return;
  await remove(ref(rtdb, `users/${uid}/devices/${deviceId}`));
  const binding = await checkDeviceBinding(deviceId, uid);
  if (binding.ownedByCurrentUser) {
    await remove(ref(rtdb, `devices/${deviceId}/owner`));
  } else if (userEmail) {
    const key = emailToRtdbKey(userEmail);
    await remove(ref(rtdb, `devices/${deviceId}/sharedWith/${key}`)).catch(
      () => {},
    );
  }
}

export async function shareDeviceWithEmailInRtdb(params: {
  deviceId: string;
  deviceName: string;
  room: string;
  ownerUid: string;
  ownerEmail: string;
  targetEmail: string;
}): Promise<{ ok: true } | { ok: false; reason: string }> {
  if (!rtdb) {
    return { ok: false, reason: "Cloud sharing is unavailable offline." };
  }
  const normalizedTarget = params.targetEmail.trim().toLowerCase();
  if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(normalizedTarget)) {
    return { ok: false, reason: "Enter a valid email address." };
  }
  if (normalizedTarget === params.ownerEmail.trim().toLowerCase()) {
    return { ok: false, reason: "You already own this purifier." };
  }
  const emailKey = emailToRtdbKey(normalizedTarget);
  const now = new Date().toISOString();
  await update(ref(rtdb, `devices/${params.deviceId}/sharedWith/${emailKey}`), {
    email: normalizedTarget,
    invitedByUid: params.ownerUid,
    invitedByEmail: params.ownerEmail.trim().toLowerCase(),
    deviceName: params.deviceName,
    room: params.room,
    sharedAt: now,
  });
  await update(ref(rtdb, `devices/_invites/${emailKey}/${params.deviceId}`), {
    deviceId: params.deviceId,
    deviceName: params.deviceName,
    room: params.room,
    ownerUid: params.ownerUid,
    ownerEmail: params.ownerEmail.trim().toLowerCase(),
    sharedAt: now,
  });
  return { ok: true };
}

export async function revokeDeviceShareInRtdb(
  deviceId: string,
  targetEmail: string,
): Promise<void> {
  if (!rtdb) return;
  const emailKey = emailToRtdbKey(targetEmail);
  await remove(ref(rtdb, `devices/${deviceId}/sharedWith/${emailKey}`));
  await remove(ref(rtdb, `devices/_invites/${emailKey}/${deviceId}`));
}

export function subscribeDeviceShareMembershipInRtdb(
  deviceId: string,
  userEmail: string,
  onRevoked: () => void,
): Unsubscribe {
  if (!rtdb || !deviceId || !userEmail.trim()) return () => {};
  const emailKey = emailToRtdbKey(userEmail);
  return onValue(
    ref(rtdb, `devices/${deviceId}/sharedWith/${emailKey}`),
    (snapshot) => {
      if (!snapshot.exists()) {
        onRevoked();
      }
    },
    () => {
      // Ignore transient listener errors
    },
  );
}

export function subscribeDeviceSharesInRtdb(
  deviceId: string,
  onShares: (shares: DeviceShareRecord[]) => void,
): Unsubscribe {
  if (!rtdb || !deviceId) {
    onShares([]);
    return () => {};
  }
  return onValue(
    ref(rtdb, `devices/${deviceId}/sharedWith`),
    (snapshot) => {
      if (!snapshot.exists()) {
        onShares([]);
        return;
      }
      const raw = snapshot.val() as Record<string, Omit<DeviceShareRecord, "emailKey">>;
      const list: DeviceShareRecord[] = Object.entries(raw)
        .filter(([, item]) => item && typeof item.email === "string")
        .map(([emailKey, item]) => ({ emailKey, ...item }));
      onShares(list);
    },
    () => {
      onShares([]);
    },
  );
}

export function subscribeIncomingDeviceInvitesInRtdb(
  userEmail: string,
  onInvites: (invites: IncomingDeviceInvite[]) => void,
): Unsubscribe {
  if (!rtdb || !userEmail.trim()) {
    onInvites([]);
    return () => {};
  }
  const emailKey = emailToRtdbKey(userEmail);
  return onValue(
    ref(rtdb, `devices/_invites/${emailKey}`),
    (snapshot) => {
      if (!snapshot.exists()) {
        onInvites([]);
        return;
      }
      const raw = snapshot.val() as Record<string, IncomingDeviceInvite>;
      const list = Object.values(raw).filter(
        (item) => item && typeof item.deviceId === "string",
      );
      onInvites(list);
    },
    () => {
      onInvites([]);
    },
  );
}

export async function acceptDeviceInviteInRtdb(
  uid: string,
  userEmail: string,
  invite: IncomingDeviceInvite,
): Promise<void> {
  if (!rtdb) return;
  const emailKey = emailToRtdbKey(userEmail);
  const now = new Date().toISOString();
  await update(ref(rtdb, `users/${uid}/devices/${invite.deviceId}`), {
    id: invite.deviceId,
    name: invite.deviceName,
    room: invite.room,
    serialNumber: invite.deviceId,
    registeredAt: now,
    shared: true,
    sharedBy: invite.ownerEmail,
  });
  await update(ref(rtdb, `devices/${invite.deviceId}/sharedWith/${emailKey}`), {
    acceptedByUid: uid,
    acceptedAt: now,
  });
  await remove(ref(rtdb, `devices/_invites/${emailKey}/${invite.deviceId}`));
}

export async function declineDeviceInviteInRtdb(
  userEmail: string,
  deviceId: string,
): Promise<void> {
  if (!rtdb) return;
  const emailKey = emailToRtdbKey(userEmail);
  await remove(ref(rtdb, `devices/_invites/${emailKey}/${deviceId}`));
  await remove(ref(rtdb, `devices/${deviceId}/sharedWith/${emailKey}`)).catch(
    () => {},
  );
}

export async function registerUserDeviceInRtdb(
  uid: string,
  device: UserRegisteredDevice,
): Promise<void> {
  if (!rtdb) return;
  await update(ref(rtdb, `users/${uid}/devices/${device.id}`), {
    id: device.id,
    name: device.name,
    room: device.room,
    serialNumber: device.serialNumber,
    registeredAt: device.registeredAt ?? new Date().toISOString(),
  });
}

export async function saveUserSettingsInRtdb(
  uid: string,
  settings: object,
): Promise<void> {
  if (!rtdb) return;
  await update(ref(rtdb, `users/${uid}/settings`), {
    ...settings,
    updatedAt: new Date().toISOString(),
  });
}

export function subscribeUserSettingsInRtdb<T extends object>(
  uid: string,
  onSettings: (settings: Partial<T>) => void,
): Unsubscribe {
  if (!rtdb) return () => {};
  return onValue(
    ref(rtdb, `users/${uid}/settings`),
    (snapshot) => {
      if (snapshot.exists()) {
        onSettings(snapshot.val() as Partial<T>);
      }
    },
    () => {
      // Ignore permission errors when rules are locked
    },
  );
}

export function subscribeUserDevicesInRtdb(
  uid: string,
  onDevices: (devices: UserRegisteredDevice[]) => void,
): Unsubscribe {
  if (!rtdb) {
    onDevices([]);
    return () => {};
  }
  return onValue(
    ref(rtdb, `users/${uid}/devices`),
    (snapshot) => {
      if (!snapshot.exists()) {
        onDevices([]);
        return;
      }
      const raw = snapshot.val() as Record<string, UserRegisteredDevice>;
      const list = Object.values(raw).filter(
        (d) =>
          d &&
          typeof d.id === "string" &&
          /^AERIS-[A-F0-9]{8,12}$/i.test(d.id) &&
          typeof d.name === "string",
      );
      onDevices(list);
    },
    () => {
      // Ensure listeners always resolve to an empty device list on permission/network errors
      onDevices([]);
    },
  );
}
