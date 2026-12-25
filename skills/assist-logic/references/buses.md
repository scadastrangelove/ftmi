# Logic bus processing

Start from an editable copy and a reference bounce. For musical choices see [bus processing](../../daw-workflows/references/session.md#bus-processing).

1. A Summing Stack routes audio together. A Folder Stack groups tracks visually. If the local UI supports creation, group contiguous tracks from the bottom up. Check the entire selected set after every change. Accessibility selection can add to a prior selection and a parent can select multiple regions.
2. Follow [each child output](../../../integrations/logic-mcp/STUDIO.md#check-a-summing-stack) to the receiving bus input and the aux destination. Missing fields mean unknown. Verify saved membership with `logic_project`. [Null the dry routed bounce](../../daw-workflows/references/tools.md#check-a-routing-change) against the original before adding processing.
3. Keep the track header in `strip.name`. Supply the observed `inspector_name` separately. After insertion confirm the selected strip, actual model, channel format and processing order. Re-read before any retry.
4. On English Logic 10.6.2 an empty EQ button and inactive gain reduction meter opened Channel EQ and Compressor in a trial. Use that fallback only on a verified empty slot when editors are welcome. Leave pre-existing windows alone.
5. On a stopped copy check `logic_compressor` with its actual side chain. Read Auto Gain, detector, mix and output gain. Check dry/wet on reverbs, especially when an aux carries the group's dry signal. Confirm values and bypass after reopening. Compare the processed result with the first mix at matched loudness.
