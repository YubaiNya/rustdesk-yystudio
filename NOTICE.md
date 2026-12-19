# YYStudio Remote Desktop

Unofficial, independently built RustDesk clients for desk.yystudio.com.cn. These builds are not signed or endorsed by the RustDesk project. This repository contains the source transformation, distribution tooling and build recipes. No account passwords are embedded.

The workflows are adapted from RustDesk 1.5.5 (c8fcee54fa301850cbe22190e0c2dc38ba4f67bf). RustDesk and changes to it are distributed under AGPL-3.0. See LICENSE and the original project at https://github.com/rustdesk/rustdesk. For each successful release, the full patched tree including hbb_common is provided with the release. The build uses the original dependency locks and preserves third-party copyright notices.

The server extension integrates with RD-API-Server v1.10.0 (copyright 2026 Gigaion LLC). Its MIT license is reproduced in [account/server/LICENSE-RD-API.txt](account/server/LICENSE-RD-API.txt). The upstream API server and its pre-existing code retain their MIT license.
