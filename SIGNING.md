# Code signing policy

TubeDrop v1.6.0 is unsigned. The following policy governs future signed releases. No certificate or approval is claimed for existing downloads.

If accepted, signed releases will carry this attribution:

> Free code signing provided by [SignPath.io](https://about.signpath.io/), certificate by [SignPath Foundation](https://signpath.org/)

## Responsibilities

[The repository owner](https://github.com/gamerinl10n) (@gamerinl10n) is the author and committer, reviews external contributions and is the designated release signing approver. External contributors cannot approve signing. All team members must use multi-factor authentication for GitHub and SignPath.

## Release checks

- Review changes from outside contributors before merging, including build scripts and workflow files.
- Use a traceable [GitHub Actions build](https://github.com/gamerinl10n/TubeDrop/actions/workflows/windows.yml) of the reviewed source. Before enabling signing, enforce the TubeDrop product name and matching version metadata in the executable and signing configuration.
- Submit only the project's own TubeDrop.exe. Exclude third-party helpers, runtimes and libraries from signing under the project certificate.
- The approver must check the commit and test results and manually approve each signing request. Verify the signature before packaging, then test both editions and publish checksums with the release.
- Identify signed releases explicitly and link this policy in their notes. Report suspicious packages through [GitHub Issues](https://github.com/gamerinl10n/TubeDrop/issues) with the release URL and file hash. The maintainer will investigate with the Foundation.

[Privacy policy](https://github.com/gamerinl10n/TubeDrop/blob/master/PRIVACY.md) · [Download guide](https://github.com/gamerinl10n/TubeDrop/blob/master/README.en.md#download)
