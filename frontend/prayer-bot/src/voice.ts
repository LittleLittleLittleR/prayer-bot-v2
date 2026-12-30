/** Records the user's voice. voiceFile.ts then turns it into a file for Telegram. */

export const MAX_SECONDS = 180
/** Plenty for speech. It keeps the longest recording far below the upload limit. */
const BITS_PER_SECOND = 32_000

export type Recorder = {
  /** Ends the recording. Calling it again does nothing. */
  stop: () => void
  /** Resolves once the recording has ended, for whatever reason. */
  finished: Promise<Blob>
}

/** Asks for the microphone and starts recording. Throws a readable error. */
export async function startRecorder(): Promise<Recorder> {
  if (!navigator.mediaDevices || !window.MediaRecorder) {
    throw new Error("This device can't record here. You can write your prayer instead.")
  }
  const stream = await navigator.mediaDevices.getUserMedia({ audio: true }).catch(() => {
    throw new Error(
      'The app has no access to a microphone. Allow it in Telegram and in your device' +
        ' settings, or write your prayer instead.',
    )
  })
  const release = () => stream.getTracks().forEach((track) => track.stop())
  try {
    // iPhones record MP4, and everything else records WebM.
    const type = ['audio/webm;codecs=opus', 'audio/mp4'].find((t) =>
      MediaRecorder.isTypeSupported(t),
    )
    const recorder = new MediaRecorder(stream, {
      mimeType: type,
      audioBitsPerSecond: BITS_PER_SECOND,
    })
    const chunks: Blob[] = []
    recorder.ondataavailable = (e) => chunks.push(e.data)
    const finished = new Promise<Blob>((resolve) => {
      recorder.onstop = () => {
        release() // turns off the device's microphone light
        resolve(new Blob(chunks, { type: recorder.mimeType }))
      }
    })
    recorder.start()
    return { stop: () => recorder.state !== 'inactive' && recorder.stop(), finished }
  } catch {
    release()
    throw new Error("This device can't record here. You can write your prayer instead.")
  }
}
