import java.io.File;
import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.Arrays;
import java.util.Comparator;
import java.util.stream.Stream;

/**
 * Runs one DaCapo luindex iteration as org.dacapo.harness.Luindex does, but with Lucene on the application class path
 * (the harness loads it through DacapoClassLoader, which archives do not serve).
 *
 * usage: LuindexDirect DATA SCRATCH FILE...   (the files of one size in DaCapo's META-INF/cnf/luindex.cnf)
 */
public final class LuindexDirect {
  public static void main(String[] a) throws Exception {
    File data = new File(a[0]), scratch = new File(a[1]);
    deleteTree(scratch.toPath());
    Files.createDirectories(scratch.toPath());
    org.dacapo.luindex.Index index = new org.dacapo.luindex.Index(scratch, data);
    long start = System.nanoTime();
    index.indexLineDoc(new File(scratch, "index"), Arrays.copyOfRange(a, 2, a.length));
    System.err.println("iteration_ms=" + (System.nanoTime() - start) / 1_000_000);
  }

  static void deleteTree(Path p) throws IOException {
    if (!Files.exists(p)) {
      return;
    }
    try (Stream<Path> s = Files.walk(p)) {
      for (Path f : (Iterable<Path>) s.sorted(Comparator.reverseOrder())::iterator) {
        Files.delete(f);
      }
    }
  }
}
