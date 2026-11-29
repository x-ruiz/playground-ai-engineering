# Profile: `java`

Apply Staff Java review criteria to `*.java`, `pom.xml`, and `build.gradle*` changes:

1. **Immutability & Defensive Copies:** Verify public value types and collections use defensive copies / unmodifiable views (`List.copyOf`, `Map.copyOf`, records) so caller mutations cannot corrupt internal state.
2. **Exception Cause Hygiene:** Ensure wrapped exceptions always preserve the root `cause` and throw domain-specific error types rather than raw `RuntimeException`.
3. **Concurrency & Thread Safety:** Flag unsynchronized mutable shared state in singleton services/mappers and non-thread-safe date/formatter reuse.
4. **Resource Closing & Nullability:** Verify `AutoCloseable` streams/clients use `try-with-resources` and nullability boundaries are validated eagerly (`Objects.requireNonNull` / explicit `@Nullable`).
