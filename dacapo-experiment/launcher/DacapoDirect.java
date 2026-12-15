import java.io.File;
import java.util.Arrays;

/**
 * Runs one luindex or lusearch iteration exactly as DaCapo's harness classes
 * (org.dacapo.harness.Luindex / Lusearch) invoke the benchmark, but with the
 * benchmark and Lucene on the application class path.
 *
 * DaCapo's own harness loads them through DacapoClassLoader, a child-first
 * URLClassLoader, and MD5-checks every input of every size before each run
 * (9 GB for luindex). Stock CDS archives only serve built-in loaders, so the
 * harness would hide any class-list effect.
 *
 * usage: DacapoDirect luindex|lusearch SCRATCH_DIR DACAPO_DIR ARGS...
 * ARGS are the benchmark's arguments for one size, from META-INF/cnf/*.cnf.
 */
public final class DacapoDirect {
  public static void main(String[] a) throws Exception {
    String benchmark = a[0];
    File scratch = new File(a[1]);
    File data = new File(a[2]);
    String[] args = Arrays.copyOfRange(a, 3, a.length);
    long start = System.nanoTime();
    switch (benchmark) {
      case "luindex": {
        org.dacapo.luindex.Index index = new org.dacapo.luindex.Index(scratch, data);
        File indexDir = new File(scratch, "index");
        String[] rest = Arrays.copyOfRange(args, 1, args.length);
        if (args[0].equals("--linedoc")) {
          index.indexLineDoc(indexDir, rest);
        } else {
          index.indexDir(indexDir, rest);
        }
        break;
      }
      case "lusearch":
        new org.dacapo.lusearch.Search().main(args);
        break;
      default:
        throw new IllegalArgumentException("unknown benchmark: " + benchmark);
    }
    System.err.println("iteration_ms=" + (System.nanoTime() - start) / 1_000_000);
  }
}
