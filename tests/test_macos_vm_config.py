import importlib.util
import pathlib
import tempfile
import unittest
from unittest.mock import patch

SRC=pathlib.Path(__file__).resolve().parents[1]/"macos_vm/share_config.py"
spec=importlib.util.spec_from_file_location("vm_share_config_test",SRC)
config=importlib.util.module_from_spec(spec);spec.loader.exec_module(config)
class VMConfigurationTests(unittest.TestCase):
    def test_custom_root_and_exclusions(self):
        with tempfile.TemporaryDirectory() as tmp:
            home=pathlib.Path(tmp).resolve()
            root=home/"My Projects";root.mkdir()
            child=root/"sample";child.mkdir()
            base=root/"filter-install";base.mkdir()
            (root/"ai-privacy-filter-private").mkdir()
            (root/".hidden").mkdir()
            (root/"linked").symlink_to(home,target_is_directory=True)
            state=base/"macos_vm/build/persistent";state.mkdir(parents=True)
            extra=home/"references";extra.mkdir()
            with patch.multiple(config,HOME=home,BASE=base,STATE=state,ROOT_CONFIG=state/"project-root.json",CONFIG=state/"vm-shares.json"):
                config.save_root(root);config.save_extras([(extra,True)])
                m=config.manifest()
                self.assertEqual(set(m["projects"]),{"sample"})
                self.assertEqual(m["guest_name"],"My Projects")
                self.assertEqual(config.guest_path(child,m),"/data/home/My Projects/sample")
                alias=next(iter(m["extras"]))
                self.assertTrue(m["extras"][alias]["read_only"])
                self.assertEqual(config.guest_path(extra,m),"/mnt/host-extra/"+alias)
                with self.assertRaises(ValueError):config.guest_path(base,m)
                with self.assertRaises(ValueError):config.save_root(home)
if __name__=="__main__":unittest.main()
