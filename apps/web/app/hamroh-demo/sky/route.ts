// One fixed, cached regional observation. No microphone, location or user data goes upstream.
export async function GET() {
  try {
    const response = await fetch(
      "https://api.open-meteo.com/v1/forecast?latitude=40.07&longitude=65.97&current=weather_code,is_day&timezone=Asia%2FTashkent",
      { next: { revalidate: 1800 }, signal: AbortSignal.timeout(5000) },
    );
    if (!response.ok) throw Error();
    const { current } = await response.json();
    const code = current?.weather_code;
    if (!Number.isInteger(code) || ![0, 1].includes(current?.is_day)) throw Error();
    const rain = (code >= 51 && code <= 67) || (code >= 80 && code <= 82) || code >= 95;
    return Response.json(
      { rain, day: !!current.is_day, sunny: code <= 1, time: current.time },
      { headers: { "Cache-Control": "public, s-maxage=900" } },
    );
  } catch {
    return Response.json({ unavailable: true }, { status: 503 });
  }
}
