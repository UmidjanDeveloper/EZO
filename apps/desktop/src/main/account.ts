export const HAMROH_API = "https://ezo-api.vercel.app";
export async function signIn(email: string, password: string, otp: string, send: typeof fetch = fetch) {
  if (!email.trim() || !password || email.length > 320 || password.length > 200 || !/^([0-9]{6})?$/.test(otp))
    return { message: "Login, parol va kodni tekshiring." };
  const r = await send(HAMROH_API + "/api/auth/login", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    redirect: "error",
    signal: AbortSignal.timeout(20000),
    body: JSON.stringify({ email: email.trim(), password, otp }),
  });
  const data = (await r.json()) as { token?: string; detail?: { code?: string }; error?: { code?: string } };
  if ((data.detail?.code ?? data.error?.code) === "otp_required")
    return { otp: true, message: "Ikki bosqichli himoya kodini kiriting." };
  if (!r.ok || typeof data.token !== "string" || !data.token)
    return {
      message:
        r.status === 429 ? "Birozdan so‘ng qayta urining." : "Kirish amalga oshmadi. Login va parolni tekshiring.",
    };
  return { token: data.token, message: "Hisob ulandi." };
}
