import java.lang.reflect.Field;
import java.nio.file.Path;
import java.security.CodeSource;
import java.util.Map;
import java.util.Optional;
import java.util.concurrent.ConcurrentHashMap;
import org.eclipse.core.runtime.adaptor.EclipseStarter;
import org.osgi.framework.Bundle;
import org.osgi.framework.connect.FrameworkUtilHelper;
import org.osgi.framework.launch.Framework;

/** Tells FrameworkUtil.getBundle which bundle a class of the application class path belongs to, by its jar's name. */
public final class ClassPathBundles implements FrameworkUtilHelper {
  private final Map<String, Bundle> bundles = new ConcurrentHashMap<>();

  @Override
  public Optional<Bundle> getBundle(Class<?> c) {
    CodeSource source = c.getProtectionDomain().getCodeSource();
    if (source == null || source.getLocation() == null) {
      return Optional.empty();
    }
    String jar = Path.of(source.getLocation().getPath()).getFileName().toString();
    Bundle known = bundles.get(jar);
    return known != null ? Optional.of(known) : find(jar);
  }

  private Optional<Bundle> find(String jar) {
    try {
      Field field = EclipseStarter.class.getDeclaredField("framework");
      field.setAccessible(true);
      Framework framework = (Framework) field.get(null);
      if (framework == null || framework.getBundleContext() == null) {
        return Optional.empty();
      }
      for (Bundle b : framework.getBundleContext().getBundles()) {
        bundles.put(b.getSymbolicName() + "_" + b.getVersion() + ".jar", b);
      }
      return Optional.ofNullable(bundles.get(jar));
    } catch (ReflectiveOperationException e) {
      throw new IllegalStateException(e);
    }
  }
}
