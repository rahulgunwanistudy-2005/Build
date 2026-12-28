import type { APIRequestContext } from "@playwright/test";

export const API = "http://localhost:8010";

/** Runs a whole rehearsal through the API (offline adapters) and returns its id. */
export async function finishedRehearsal(request: APIRequestContext): Promise<string> {
  const lesson = await request.post(`${API}/v1/lessons`, {
    data: {
      title: "Photosynthesis",
      subject: "Biology",
      grade: "Grade 7",
      text: "Bài học quang hợp: diệp lục, glucôzơ, khí cacbonic.",
    },
  });
  const { lesson_id } = await lesson.json();
  const started = await request.post(`${API}/v1/rehearsals`, { data: { lesson_id } });
  const { rehearsal_id } = await started.json();
  const wav = Buffer.concat([Buffer.from("RIFF"), Buffer.alloc(4000)]);
  await request.post(`${API}/v1/rehearsals/${rehearsal_id}/audio?offset_ms=0`, {
    multipart: { file: { name: "a.wav", mimeType: "audio/wav", buffer: wav } },
  });
  const finished = await request.post(`${API}/v1/rehearsals/${rehearsal_id}/finish`);
  if (!finished.ok()) throw new Error(`finish failed: ${finished.status()} ${await finished.text()}`);
  return rehearsal_id;
}
