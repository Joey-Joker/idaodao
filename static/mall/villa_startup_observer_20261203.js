// Finite, read-only startup samples; API reference: https://frida.re/docs/javascript-api/
(() => {
    const started = Date.now();
    const delays = globalThis.VILLA_STARTUP_SAMPLE_DELAYS_MS ?? [20000, 45000];
    function addressInfo(address) {
        const module = Process.findModuleByAddress(address);
        return {address: String(address), module: module === null ? null : module.name,
            offset: module === null ? null : String(address.sub(module.base)),
            reference_va: module !== null && module.name === 'WuXia_Client_dx12.exe'
                ? String(address.sub(module.base).add(0x400000)) : null};
    }
    function sample(delay) {
        try {
            const all = Process.enumerateThreads();
            const threads = all.slice(0, 160).map((thread, index) => {
                const row = {id: thread.id, name: thread.name ?? null, state: thread.state,
                    pc: addressInfo(thread.context.pc), backtrace_sampled: index < 12};
                if (index < 12) {
                    try {
                        row.frames = Thread.backtrace(thread.context, Backtracer.ACCURATE).slice(0, 16).map(addressInfo);
                    } catch (error) {
                        row.backtrace_error = String(error);
                    }
                }
                return row;
            });
            send({kind: 'villa_startup_thread_sample', pid: Process.id, requested_delay_ms: delay,
                elapsed_ms: Date.now()-started, total_threads: all.length,
                omitted_threads: all.length-threads.length, backtrace_thread_limit: 12,
                frame_limit: 16, read_only: true, threads});
        } catch (error) {
            send({kind: 'villa_startup_sample_error', pid: Process.id,
                requested_delay_ms: delay, elapsed_ms: Date.now()-started, error: String(error)});
        }
    }
    for (const delay of delays) setTimeout(() => sample(delay), delay);
    send({kind: 'villa_startup_observer_ready', pid: Process.id, delays_ms: delays, read_only: true});
})();
