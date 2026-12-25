# Security

## Report privately

If the repository has a **Security → Report a vulnerability** option, use it.
Otherwise, contact a maintainer through a verified private channel on their
public profile. If neither channel is available, request a private contact in
a public issue without disclosing the problem. Do not post sensitive details
in an issue, pull request, workflow log, or public paste.

Include the affected version or commit, expected behavior, actual impact and
a minimal example made from fictional records. Remove personal data, secrets,
private provider responses, and identifiers. If a credential was exposed,
contact its issuer promptly and arrange revocation. Never include the
credential in a report.

## Trust boundaries

- Validate against an independently trusted snapshot. The library checks
  references and structured values. It does not verify publisher identity,
  infer whether prose follows from a citation, or grant data rights.
- Treat report text, URLs and provider output as untrusted when displaying
  them. Limit input sizes upstream. Do not follow embedded links automatically.
- Use a separate private checkpoint directory for each trust boundary. Keep
  credentials out of cache keys, exceptions, logs and fixtures. The local
  store provides neither encryption nor authenticated storage.
- Review third-party agents before execution. They run as Python code with
  the permissions and network access of the host process.

During pre-release development, report issues against the latest available
revision and include any earlier revisions known to be affected.
