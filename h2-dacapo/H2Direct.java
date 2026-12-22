import java.io.File;
import java.util.Arrays;
import java.util.TreeMap;

/**
 * Runs one DaCapo h2 iteration with the calls org.dacapo.harness.H2 makes on org.dacapo.h2.TPCC
 * (make, prepare, preIteration, iteration, postIteration), but with h2, derby and the benchmark on the
 * application class path instead of DaCapo's child-first DacapoClassLoader, which CDS archives do not serve.
 *
 * usage: H2Direct SIZE SCRATCH_DIR ARGS...
 * ARGS are the size's arguments from DaCapo's META-INF/cnf/h2.cnf; one terminal per CPU, as its per_cpu thread model.
 */
public final class H2Direct {
  public static void main(String[] a) throws Exception {
    String size = a[0];
    File scratch = new File(a[1]);
    TreeMap<String, String> threads = new TreeMap<>();
    threads.put(size, Integer.toString(Runtime.getRuntime().availableProcessors()));
    TreeMap<String, String[]> args = new TreeMap<>();
    args.put(size, Arrays.copyOfRange(a, 2, a.length));

    org.dacapo.h2.TPCC tpcc = org.dacapo.h2.TPCC.make(threads, args, scratch, false, false);
    System.out.println("Preparing the H2 database...");
    tpcc.prepare(size);
    tpcc.preIteration(size);
    long start = System.nanoTime();
    tpcc.iteration(size);
    System.err.println("iteration_ms=" + (System.nanoTime() - start) / 1_000_000);
    tpcc.postIteration(size);
  }
}
