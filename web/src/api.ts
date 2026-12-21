/**
 * عميل API موحد لواجهة سند PWA مع دعم WebAuthn Passkeys وBearer JWT.
 */

export async function apiFetch<T = unknown>(
  path: string,
  init: RequestInit = {}
): Promise<T> {
  const headers = new Headers(init.headers || {});
  if (!(init.body instanceof FormData) && !headers.has('Content-Type')) {
    headers.set('Content-Type', 'application/json');
  }
  const res = await fetch(path, {
    ...init,
    headers,
    credentials: 'include',
  });
  if (!res.ok) {
    let msg = `خطأ (${res.status})`;
    try {
      const err = await res.json();
      msg = err.detail || err.message || msg;
    } catch {
      /* ignore */
    }
    throw new Error(msg);
  }
  return (await res.json()) as T;
}

function b64urlToBuf(b64url: string): ArrayBuffer {
  const pad = '='.repeat((4 - (b64url.length % 4)) % 4);
  const bin = atob(b64url.replace(/-/g, '+').replace(/_/g, '/') + pad);
  const bytes = new Uint8Array(bin.length);
  for (let i = 0; i < bin.length; i++) bytes[i] = bin.charCodeAt(i);
  return bytes.buffer;
}

function bufToB64url(buf: ArrayBuffer): string {
  const bytes = new Uint8Array(buf);
  let bin = '';
  for (let i = 0; i < bytes.length; i++) bin += String.fromCharCode(bytes[i]);
  return btoa(bin).replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, '');
}

export async function registerPasskey(label: string): Promise<void> {
  const { challenge_id, options } = await apiFetch<{
    challenge_id: string;
    options: Record<string, unknown>;
  }>('/v1/auth/passkey/register/options', { method: 'POST' });

  const pubKey: PublicKeyCredentialCreationOptions = {
    ...(options as unknown as PublicKeyCredentialCreationOptions),
    challenge: b64urlToBuf(String(options.challenge)),
    user: {
      ...(options.user as PublicKeyCredentialUserEntity),
      id: b64urlToBuf(String((options.user as Record<string, unknown>).id)),
    },
    excludeCredentials: Array.isArray(options.excludeCredentials)
      ? options.excludeCredentials.map((c: Record<string, unknown>) => ({
          type: 'public-key' as const,
          id: b64urlToBuf(String(c.id)),
        }))
      : [],
  };

  const cred = (await navigator.credentials.create({
    publicKey: pubKey,
  })) as PublicKeyCredential | null;
  if (!cred) throw new Error('تم إلغاء إنشاء مفتاح المرور');

  const resp = cred.response as AuthenticatorAttestationResponse;
  await apiFetch('/v1/auth/passkey/register/verify', {
    method: 'POST',
    body: JSON.stringify({
      challenge_id,
      label,
      credential: {
        id: cred.id,
        rawId: bufToB64url(cred.rawId),
        type: cred.type,
        response: {
          clientDataJSON: bufToB64url(resp.clientDataJSON),
          attestationObject: bufToB64url(resp.attestationObject),
        },
      },
    }),
  });
}

export async function loginPasskey(): Promise<void> {
  const { challenge_id, options } = await apiFetch<{
    challenge_id: string;
    options: Record<string, unknown>;
  }>('/v1/auth/passkey/login/options', { method: 'POST' });

  const pubKey: PublicKeyCredentialRequestOptions = {
    ...(options as unknown as PublicKeyCredentialRequestOptions),
    challenge: b64urlToBuf(String(options.challenge)),
    allowCredentials: Array.isArray(options.allowCredentials)
      ? options.allowCredentials.map((c: Record<string, unknown>) => ({
          type: 'public-key' as const,
          id: b64urlToBuf(String(c.id)),
        }))
      : [],
  };

  const cred = (await navigator.credentials.get({
    publicKey: pubKey,
  })) as PublicKeyCredential | null;
  if (!cred) throw new Error('تم إلغاء تسجيل الدخول');

  const resp = cred.response as AuthenticatorAssertionResponse;
  await apiFetch('/v1/auth/passkey/login/verify', {
    method: 'POST',
    body: JSON.stringify({
      challenge_id,
      credential: {
        id: cred.id,
        rawId: bufToB64url(cred.rawId),
        type: cred.type,
        response: {
          clientDataJSON: bufToB64url(resp.clientDataJSON),
          authenticatorData: bufToB64url(resp.authenticatorData),
          signature: bufToB64url(resp.signature),
          userHandle: resp.userHandle ? bufToB64url(resp.userHandle) : null,
        },
      },
    }),
  });
}
