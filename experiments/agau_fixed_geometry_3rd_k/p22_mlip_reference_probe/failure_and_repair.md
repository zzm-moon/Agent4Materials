# P22 failure and P22b repair

P22 job 4097516 failed before model inference (3 seconds, exit 1:0). The source-hash assertion in the launch preflight failed. P22b used a separate frozen request and Linux-LF source packaging; job 4097537 completed. No missing descriptor or model weight was fabricated.

The preflight checks the Python files listed in `source_sha256`, not the hash of `run.sh`. Earlier wording attributing the mismatch specifically to `run.sh` was too precise and is corrected here. Local byte-level CRLF/LF diagnostics are retained privately. This is a packaging/preflight failure, not a physical-model accuracy failure.

Transfer exact bytes, normalize LF before hashing, verify remote source hashes, run `bash -n`, then submit once. Preserve failed attempts and separate any authorized repair budget. Do not weaken model identity or scientific checks to make the preflight pass.
