# Known limitations

- **Transports.** The observer captures stdio servers. Remote Streamable HTTP servers are not observed at the wire level yet; their stages are reported as not observed.
- **Kiro CLI, not the IDE.** Results describe Kiro CLI behavior on the tested version. They are not proof of Kiro IDE behavior.
- **Tested platforms.** Results have been recorded on macOS (Apple Silicon). Other platforms are not claimed until they are tested.
- **Model behavior.** Kiro is an agent. It may decline to call the tool or change the arguments. Wiretrace reports that as unresolved (`client_not_invoked` or `probe_mismatch`), never as a server failure.
- **Observer effect.** The stdio observer adds a process between the client and the server. It relays bytes unchanged, but it can shift startup timing slightly.
- **Minimality.** Reduction is minimal only with respect to the elements you declared removable, and only when every single removal was tested.
- **Repairs.** A verified repair applies to the tested conditions. It is not a guarantee for every environment.
- **Controlled scenarios.** Examples use small fixture servers to create known conditions with real clients. They are labeled and are not evidence that a historical defect still exists.
- **Kiro Crew.** Conductor sessions are started from the Crew chat. Crew does not expose an API to start one programmatically, so the app links the session to the investigation after it starts.
