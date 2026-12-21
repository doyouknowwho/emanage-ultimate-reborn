// DumpDwordTable.java
// Dump a dword table from program memory.
//
// Usage:
//   analyzeHeadless.bat <projectDir> <projectName> \
//       -process "eManagerII.exe" -noanalysis \
//       -scriptPath "<workspace>\scripts" \
//       -postScript DumpDwordTable.java 00434828 18 <outputFile>
//
// @category EMU_RE

import ghidra.app.script.GhidraScript;
import ghidra.program.model.address.Address;
import ghidra.program.model.listing.Function;
import ghidra.program.model.mem.Memory;

import java.io.File;
import java.io.PrintWriter;

public class DumpDwordTable extends GhidraScript {

    @Override
    public void run() throws Exception {
        String[] args = getScriptArgs();
        if (args.length < 3) {
            throw new IllegalArgumentException("Usage: DumpDwordTable.java <startAddr> <count> <outputFile>");
        }

        Address start = toAddr(args[0]);
        int count = Integer.parseInt(args[1]);
        File outputFile = new File(args[2]);
        File parent = outputFile.getParentFile();
        if (parent != null) {
            parent.mkdirs();
        }

        Memory memory = currentProgram.getMemory();

        try (PrintWriter out = new PrintWriter(outputFile, "UTF-8")) {
            out.println("DumpDwordTable — " + currentProgram.getName());
            out.println("Start: " + start);
            out.println("Count: " + count);
            out.println();

            for (int index = 0; index < count; index++) {
                Address entryAddress = start.add(index * 4L);
                int rawValue = memory.getInt(entryAddress);
                long unsignedValue = rawValue & 0xffffffffL;
                Address target = toAddr(unsignedValue);
                Function function = getFunctionContaining(target);

                out.printf("[%02d] %s -> 0x%08X", index, entryAddress, unsignedValue);
                if (function != null) {
                    out.printf("  (%s @ %s)", function.getName(), function.getEntryPoint());
                }
                out.println();
            }
        }

        println("Wrote dword table to: " + outputFile.getAbsolutePath());
    }
}