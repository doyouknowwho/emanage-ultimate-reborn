// GhidraExportAll.java
// Ghidra headless Java script — exports all RE data from a loaded binary
//
// Usage:
//   analyzeHeadless.bat C:\Users\<you> EMU_ReverseEngineering
//       -process "eManagerII.exe" -noanalysis
//       -ScriptPath "<workspace>\scripts"
//       -postScript GhidraExportAll.java
//
// @category EMU_RE

import ghidra.app.decompiler.DecompInterface;
import ghidra.app.decompiler.DecompileOptions;
import ghidra.app.decompiler.DecompileResults;
import ghidra.app.decompiler.DecompiledFunction;
import ghidra.app.script.GhidraScript;
import ghidra.program.model.address.Address;
import ghidra.program.model.address.AddressIterator;
import ghidra.program.model.data.DataType;
import ghidra.program.model.listing.Data;
import ghidra.program.model.listing.DataIterator;
import ghidra.program.model.listing.Function;
import ghidra.program.model.listing.FunctionIterator;
import ghidra.program.model.listing.FunctionManager;
import ghidra.program.model.listing.Listing;
import ghidra.program.model.listing.Parameter;
import ghidra.program.model.symbol.ExternalLocation;
import ghidra.program.model.symbol.ExternalLocationIterator;
import ghidra.program.model.symbol.ExternalManager;
import ghidra.program.model.symbol.Symbol;
import ghidra.program.model.symbol.SymbolTable;

import java.io.File;
import java.io.FileWriter;
import java.io.PrintWriter;
import java.util.Set;

public class GhidraExportAll extends GhidraScript {

    private static final String DEFAULT_OUTPUT_DIR = "C:\\path\\to\\emanage-ultimate-reborn\\ghidra_exports";

    private String getOutputDir() {
        String envDir = System.getenv("GHIDRA_EXPORT_OUTPUT_DIR");
        if (envDir != null && !envDir.isBlank()) {
            return envDir;
        }
        return DEFAULT_OUTPUT_DIR;
    }

    @Override
    public void run() throws Exception {
        String outputDir = getOutputDir();
        new File(outputDir).mkdirs();
        new File(outputDir + "/decompiled").mkdirs();

        println("");
        println("============================================================");
        println("GhidraExportAll — " + currentProgram.getName());
        println("Output: " + outputDir);
        println("============================================================");

        exportFunctions();
        exportImports();
        exportExports();
        exportStrings();
        exportCallGraph();
        decompileAll(outputDir);

        println("");
        println("============================================================");
        println("EXPORT COMPLETE — " + outputDir);
        println("============================================================");
    }

    // ─── FUNCTIONS ────────────────────────────────────────────────────────────

    private void exportFunctions() throws Exception {
        println("\n[1/6] Exporting functions...");
        String outputDir = getOutputDir();
        StringBuilder sb = new StringBuilder("[\n");
        FunctionManager fm = currentProgram.getFunctionManager();
        FunctionIterator iter = fm.getFunctions(true);
        boolean first = true;
        int count = 0;
        while (iter.hasNext()) {
            Function f = iter.next();
            if (!first)
                sb.append(",\n");
            first = false;
            count++;

            sb.append("  {\"name\":").append(jstr(f.getName()));
            sb.append(",\"name_full\":").append(jstr(f.getName(true)));
            sb.append(",\"address\":\"").append(f.getEntryPoint()).append("\"");
            sb.append(",\"size\":").append(f.getBody().getNumAddresses());
            sb.append(",\"is_external\":").append(f.isExternal());
            sb.append(",\"is_thunk\":").append(f.isThunk());
            sb.append(",\"return_type\":").append(
                    jstr(f.getReturnType() != null ? f.getReturnType().toString() : ""));
            sb.append(",\"calling_convention\":").append(
                    jstr(f.getCallingConventionName() != null ? f.getCallingConventionName() : ""));

            // Parameters
            sb.append(",\"params\":[");
            Parameter[] params = f.getParameters();
            for (int i = 0; i < params.length; i++) {
                if (i > 0)
                    sb.append(",");
                sb.append("{\"name\":").append(jstr(params[i].getName()));
                sb.append(",\"type\":").append(jstr(params[i].getDataType().toString()));
                sb.append("}");
            }
            sb.append("]}");
        }
        sb.append("\n]");
        writeFile(outputDir + "/functions.json", sb.toString());
        println("  -> " + count + " functions");
    }

    // ─── IMPORTS ──────────────────────────────────────────────────────────────

    private void exportImports() throws Exception {
        println("\n[2/6] Exporting imports...");
        String outputDir = getOutputDir();
        StringBuilder sb = new StringBuilder("[\n");
        ExternalManager extMgr = currentProgram.getExternalManager();
        boolean first = true;
        int count = 0;
        for (String libName : extMgr.getExternalLibraryNames()) {
            ExternalLocationIterator locIter = extMgr.getExternalLocations(libName);
            while (locIter.hasNext()) {
                ExternalLocation loc = locIter.next();
                if (!first)
                    sb.append(",\n");
                first = false;
                count++;
                sb.append("  {\"library\":").append(jstr(libName));
                sb.append(",\"name\":").append(jstr(loc.getLabel() != null ? loc.getLabel() : ""));
                sb.append(",\"address\":\"")
                        .append(loc.getAddress() != null ? loc.getAddress() : "")
                        .append("\"}");
            }
        }
        sb.append("\n]");
        writeFile(outputDir + "/imports.json", sb.toString());
        println("  -> " + count + " imports");
    }

    // ─── EXPORTS ──────────────────────────────────────────────────────────────

    private void exportExports() throws Exception {
        println("\n[3/6] Exporting PE exports...");
        String outputDir = getOutputDir();
        StringBuilder sb = new StringBuilder("[\n");
        SymbolTable symTable = currentProgram.getSymbolTable();
        AddressIterator iter = symTable.getExternalEntryPointIterator();
        boolean first = true;
        int count = 0;
        while (iter.hasNext()) {
            Address addr = iter.next();
            Symbol sym = symTable.getPrimarySymbol(addr);
            if (sym != null) {
                if (!first)
                    sb.append(",\n");
                first = false;
                count++;
                sb.append("  {\"name\":").append(jstr(sym.getName()));
                sb.append(",\"address\":\"").append(addr).append("\"}");
            }
        }
        sb.append("\n]");
        writeFile(outputDir + "/exports.json", sb.toString());
        println("  -> " + count + " exports");
    }

    // ─── STRINGS ──────────────────────────────────────────────────────────────

    private void exportStrings() throws Exception {
        println("\n[4/6] Exporting strings...");
        String outputDir = getOutputDir();
        StringBuilder sb = new StringBuilder("[\n");
        Listing listing = currentProgram.getListing();
        DataIterator iter = listing.getDefinedData(true);
        boolean first = true;
        int count = 0;
        while (iter.hasNext()) {
            Data d = iter.next();
            try {
                String typeName = d.getDataType().getName().toLowerCase();
                if (typeName.contains("string") || typeName.contains("unicode")) {
                    Object val = d.getValue();
                    if (val != null) {
                        String strVal = val.toString();
                        if (strVal.length() > 500)
                            strVal = strVal.substring(0, 500);
                        if (!first)
                            sb.append(",\n");
                        first = false;
                        count++;
                        sb.append("  {\"address\":\"").append(d.getAddress()).append("\"");
                        sb.append(",\"type\":").append(jstr(d.getDataType().getName()));
                        sb.append(",\"value\":").append(jstr(strVal)).append("}");
                    }
                }
            } catch (Exception e) {
                // skip malformed data entries
            }
        }
        sb.append("\n]");
        writeFile(outputDir + "/strings.json", sb.toString());
        println("  -> " + count + " strings");
    }

    // ─── CALL GRAPH ───────────────────────────────────────────────────────────

    private void exportCallGraph() throws Exception {
        println("\n[5/6] Exporting call graph...");
        String outputDir = getOutputDir();
        StringBuilder sb = new StringBuilder("{\n");
        FunctionManager fm = currentProgram.getFunctionManager();
        FunctionIterator iter = fm.getFunctions(true);
        boolean firstFunc = true;
        int count = 0;
        while (iter.hasNext()) {
            Function f = iter.next();
            if (f.isExternal())
                continue;
            count++;
            if (!firstFunc)
                sb.append(",\n");
            firstFunc = false;

            String key = f.getName() + "@" + f.getEntryPoint().toString();
            sb.append("  ").append(jstr(key)).append(":{\n");
            sb.append("    \"name\":").append(jstr(f.getName())).append(",\n");
            sb.append("    \"address\":\"").append(f.getEntryPoint()).append("\",\n");
            sb.append("    \"callees\":[\n");

            Set<Function> callees = f.getCalledFunctions(monitor);
            boolean firstCallee = true;
            for (Function callee : callees) {
                if (!firstCallee)
                    sb.append(",\n");
                firstCallee = false;
                sb.append("      {\"name\":").append(jstr(callee.getName()));
                sb.append(",\"address\":\"").append(callee.getEntryPoint()).append("\"");
                sb.append(",\"is_external\":").append(callee.isExternal()).append("}");
            }
            sb.append("\n    ]\n  }");
        }
        sb.append("\n}");
        writeFile(outputDir + "/call_graph.json", sb.toString());
        println("  -> " + count + " entries in call graph");
    }

    // ─── DECOMPILE ────────────────────────────────────────────────────────────

    private void decompileAll(String outputDir) throws Exception {
        println("\n[6/6] Decompiling all functions...");
        File decompDir = new File(outputDir + "/decompiled");
        decompDir.mkdirs();

        DecompInterface decomp = new DecompInterface();
        DecompileOptions opts = new DecompileOptions();
        decomp.setOptions(opts);
        decomp.openProgram(currentProgram);

        FunctionManager fm = currentProgram.getFunctionManager();
        int total = fm.getFunctionCount();
        FunctionIterator iter = fm.getFunctions(true);
        int count = 0, success = 0, failed = 0;

        while (iter.hasNext()) {
            Function f = iter.next();
            if (f.isExternal())
                continue;
            count++;

            if (count % 100 == 0) {
                println("  [decompile] " + count + "/" + total +
                        " (ok=" + success + ", fail=" + failed + ")");
            }

            try {
                DecompileResults res = decomp.decompileFunction(f, 60, monitor);
                if (res != null && res.decompileCompleted()) {
                    DecompiledFunction dc = res.getDecompiledFunction();
                    if (dc != null) {
                        String safeName = f.getName().replaceAll("[/\\\\:*?\"<>|]", "_");
                        if (safeName.length() > 80)
                            safeName = safeName.substring(0, 80);
                        String fname = safeName + "__" + f.getEntryPoint().toString() + ".c";
                        File outFile = new File(decompDir, fname);
                        try (PrintWriter pw = new PrintWriter(new FileWriter(outFile))) {
                            pw.println("// Function: " + f.getName() + " @ " + f.getEntryPoint());
                            pw.println("// Size: " + f.getBody().getNumAddresses() + " bytes");
                            pw.println();
                            pw.print(dc.getC());
                        }
                        success++;
                    } else {
                        failed++;
                    }
                } else {
                    failed++;
                }
            } catch (Exception e) {
                println("  [decompile] ERROR on " + f.getName() + ": " + e.getMessage());
                failed++;
            }
        }

        decomp.dispose();
        println("  -> decompiled: " + success + "/" + count + " ok, " + failed + " failed");
    }

    // ─── HELPERS ──────────────────────────────────────────────────────────────

    /** JSON-safe string, with null handling */
    private String jstr(String s) {
        if (s == null)
            return "null";
        s = s.replace("\\", "\\\\")
                .replace("\"", "\\\"")
                .replace("\n", "\\n")
                .replace("\r", "\\r")
                .replace("\t", "\\t");
        return "\"" + s + "\"";
    }

    private void writeFile(String path, String content) throws Exception {
        try (PrintWriter pw = new PrintWriter(new FileWriter(new File(path)))) {
            pw.print(content);
        }
        println("  -> written: " + path);
    }
}
