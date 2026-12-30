/** In a file of its own, because the page loads it only when someone has recorded. */
import {
  BlobSource,
  BufferTarget,
  Conversion,
  Input,
  MP4,
  Mp4OutputFormat,
  OggOutputFormat,
  Output,
  WEBM,
} from 'mediabunny'

/**
 * Repackages a recording as Ogg, or as MP4 if it holds AAC sound, without changing the
 * sound itself. Telegram accepts only these. The new file holds nothing but the sound.
 */
export async function toVoiceFile(recording: Blob): Promise<Blob> {
  const input = new Input({ source: new BlobSource(recording), formats: [WEBM, MP4] })
  const track = await input.getPrimaryAudioTrack()
  const isOpus = (await track?.getCodec()) === 'opus'
  const target = new BufferTarget()
  const output = new Output({
    format: isOpus ? new OggOutputFormat() : new Mp4OutputFormat(),
    target,
  })
  const conversion = await Conversion.init({ input, output, tags: {} })
  await conversion.execute()
  if (!target.buffer) throw new Error('empty recording')
  return new Blob([target.buffer], { type: isOpus ? 'audio/ogg' : 'audio/mp4' })
}
