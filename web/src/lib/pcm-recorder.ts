/**
 * Captures the teacher's microphone as 16 kHz mono PCM for pronunciation assessment and the lifeline.
 * Separate from the Agora RTC track so the lifeline can mute what the class hears while still recording.
 */

const WORKLET = `
class Tap extends AudioWorkletProcessor {
  process(inputs) {
    const ch = inputs[0] && inputs[0][0];
    if (ch) this.port.postMessage(ch.slice(0));
    return true;
  }
}
registerProcessor("classact-tap", Tap);
`;

export const TARGET_RATE = 16000;

export function encodeWav(samples: Int16Array, sampleRate = TARGET_RATE): Blob {
  const buffer = new ArrayBuffer(44 + samples.length * 2);
  const v = new DataView(buffer);
  const str = (o: number, s: string) => [...s].forEach((c, i) => v.setUint8(o + i, c.charCodeAt(0)));
  str(0, "RIFF");
  v.setUint32(4, 36 + samples.length * 2, true);
  str(8, "WAVE");
  str(12, "fmt ");
  v.setUint32(16, 16, true);
  v.setUint16(20, 1, true);
  v.setUint16(22, 1, true);
  v.setUint32(24, sampleRate, true);
  v.setUint32(28, sampleRate * 2, true);
  v.setUint16(32, 2, true);
  v.setUint16(34, 16, true);
  str(36, "data");
  v.setUint32(40, samples.length * 2, true);
  new Int16Array(buffer, 44).set(samples);
  return new Blob([buffer], { type: "audio/wav" });
}

/** Linear-interpolation downsampler from the device rate to 16 kHz, float -> int16. */
export function downsample(input: Float32Array, fromRate: number, toRate = TARGET_RATE): Int16Array {
  if (fromRate === toRate) return Int16Array.from(input, (x) => Math.max(-1, Math.min(1, x)) * 0x7fff);
  const ratio = fromRate / toRate;
  const out = new Int16Array(Math.floor(input.length / ratio));
  for (let i = 0; i < out.length; i++) {
    const pos = i * ratio;
    const i0 = Math.floor(pos);
    const i1 = Math.min(i0 + 1, input.length - 1);
    const s = input[i0] + (input[i1] - input[i0]) * (pos - i0);
    out[i] = Math.max(-1, Math.min(1, s)) * 0x7fff;
  }
  return out;
}

function concat(chunks: Int16Array[]): Int16Array {
  const total = chunks.reduce((n, c) => n + c.length, 0);
  const out = new Int16Array(total);
  let off = 0;
  for (const c of chunks) {
    out.set(c, off);
    off += c.length;
  }
  return out;
}

export type Segment = { wav: Blob; offsetMs: number; durationMs: number };

export class PcmRecorder {
  private ctx: AudioContext | null = null;
  private stream: MediaStream | null = null;
  private node: AudioWorkletNode | null = null;
  private segment: Int16Array[] = [];
  private segmentSamples = 0;
  private segmentStartSample = 0;
  private totalSamples = 0;
  private whisper: Int16Array[] | null = null;
  private level = 0;

  constructor(
    private readonly onSegment: (s: Segment) => void,
    private readonly segmentSeconds = 18,
  ) {}

  async start(): Promise<void> {
    this.stream = await navigator.mediaDevices.getUserMedia({
      audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true, channelCount: 1 },
    });
    this.ctx = new AudioContext();
    const url = URL.createObjectURL(new Blob([WORKLET], { type: "application/javascript" }));
    await this.ctx.audioWorklet.addModule(url);
    URL.revokeObjectURL(url);
    const source = this.ctx.createMediaStreamSource(this.stream);
    this.node = new AudioWorkletNode(this.ctx, "classact-tap");
    const rate = this.ctx.sampleRate;
    this.node.port.onmessage = (e: MessageEvent<Float32Array>) => this.push(downsample(e.data, rate), e.data);
    source.connect(this.node);
  }

  private push(pcm: Int16Array, raw: Float32Array) {
    let peak = 0;
    for (let i = 0; i < raw.length; i++) peak = Math.max(peak, Math.abs(raw[i]));
    this.level = this.level * 0.8 + peak * 0.2;
    this.totalSamples += pcm.length;
    if (this.whisper) {
      this.whisper.push(pcm);
      return;
    }
    this.segment.push(pcm);
    this.segmentSamples += pcm.length;
    if (this.segmentSamples >= this.segmentSeconds * TARGET_RATE) this.flush();
  }

  /** 0..1 smoothed input level for the mic meter. */
  getLevel(): number {
    return Math.min(1, this.level * 2.2);
  }

  flush(): Segment | null {
    if (this.segmentSamples < TARGET_RATE * 1.5) return null;
    const samples = concat(this.segment);
    const seg = {
      wav: encodeWav(samples),
      offsetMs: (this.segmentStartSample / TARGET_RATE) * 1000,
      durationMs: (samples.length / TARGET_RATE) * 1000,
    };
    this.segment = [];
    this.segmentSamples = 0;
    this.segmentStartSample = this.totalSamples;
    this.onSegment(seg);
    return seg;
  }

  /** While a whisper is recording, audio is kept out of pronunciation segments. */
  beginWhisper() {
    this.flush();
    this.whisper = [];
  }

  endWhisper(): Blob | null {
    const chunks = this.whisper;
    this.whisper = null;
    this.segmentStartSample = this.totalSamples;
    if (!chunks || chunks.reduce((n, c) => n + c.length, 0) < TARGET_RATE * 0.4) return null;
    return encodeWav(concat(chunks));
  }

  async stop(): Promise<void> {
    this.node?.disconnect();
    this.stream?.getTracks().forEach((t) => t.stop());
    await this.ctx?.close();
    this.ctx = null;
  }
}
