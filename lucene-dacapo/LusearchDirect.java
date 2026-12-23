import java.io.File;
import java.nio.file.Files;
import java.util.Arrays;

/**
 * Runs one DaCapo lusearch iteration as org.dacapo.harness.Lusearch does, but with Lucene on the application class path
 * (the harness loads it through DacapoClassLoader, which archives do not serve).
 *
 * usage: LusearchDirect SCRATCH ARGS...   (the arguments of one size in DaCapo's META-INF/cnf/lusearch.cnf)
 */
public final class LusearchDirect {
  public static void main(String[] a) throws Exception {
    File scratch = new File(a[0]);
    LuindexDirect.deleteTree(scratch.toPath());
    Files.createDirectories(scratch.toPath());
    long start = System.nanoTime();
    new org.dacapo.lusearch.Search().main(Arrays.copyOfRange(a, 1, a.length));
    System.err.println("iteration_ms=" + (System.nanoTime() - start) / 1_000_000);
  }
}
