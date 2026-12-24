import { sha256 } from "@noble/hashes/sha256";
import { bytesToHex } from "@noble/hashes/utils";
import api from "@/org/lib/api";

export function uploadsPath(projectId) {
  return "/projects/" + encodeURIComponent(projectId) + "/drive/uploads";
}

// Keep at most one block in memory during the preflight pass. The digest binds
// a resumed transfer to the entire file, including bytes already sent to Drive.
export function readBlock(blob, signal) {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    const abort = () => reader.abort();
    signal.addEventListener("abort", abort, { once: true });
    reader.onloadend = () => {
      signal.removeEventListener("abort", abort);
      if (!reader.result || signal.aborted) reject(new Error("read"));
      else resolve(new Uint8Array(reader.result));
    };
    reader.readAsArrayBuffer(blob);
  });
}

export async function fingerprint(file, chunkSize, signal, progress) {
  const hash = sha256.create();
  try {
    for (let start = 0; start < file.size; start += chunkSize) {
      if (signal.aborted) throw new Error("paused");
      const block = await readBlock(file.slice(start, start + chunkSize), signal);
      hash.update(block);
      progress(start + block.length);
    }
    return bytesToHex(hash.digest());
  } finally {
    hash.destroy();
  }
}

const uuid4 = /^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/i;
export const sameFile = (job, item) => job.name === item.name && job.size === item.size &&
  job.folder === item.folder && job.sha256 === item.sha256;

// Whitelist request fields. In particular, no external URL or upload token is
// ever used by the browser. The API is the sole authority for committed offsets.
export async function sendToDrive(path, item, chunkSize, file, signal, acknowledge) {
  const { id, name, size, sha256: digest, title, category, folder } = item;
  const payload = { id, name, size, sha256: digest, title, category, folder };
  const options = { signal, timeout: 120000 };
  let { data: job } = await api.post(path, payload, options);
  // The server can return a previous transfer for a duplicate request.
  // Bind all subsequent writes to that UUID and recheck the metadata on each reply.
  const transferId = job?.id;
  if (!uuid4.test(transferId)) throw new Error("state");
  let previous = -1;
  while (!signal.aborted) {
    if (!job || job.id !== transferId || !sameFile(job, item) ||
        job.title !== title || job.category !== category || typeof job.complete !== "boolean" ||
        !Number.isSafeInteger(job.offset) || job.offset <= previous || job.offset > size ||
        job.complete !== (job.offset === size)) throw new Error("state");
    acknowledge(job);
    if (job.complete) return job;
    const end = Math.min(size, job.offset + chunkSize);
    previous = job.offset;
    const result = await api.put(path + "/" + encodeURIComponent(transferId), file.slice(previous, end), {
      ...options, params: { offset: previous }, headers: { "Content-Type": "application/octet-stream" },
    });
    job = result.data;
    if (job?.offset > end) throw new Error("state");
  }
  throw new Error("paused");
}
