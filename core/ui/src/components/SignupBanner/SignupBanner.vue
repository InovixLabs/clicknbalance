<template>
	<!-- shows nothing -->
</template>
<script setup lang="ts">
// This banner advertised a hosting service, which ClickNBalance has no part in. It stays, empty, because the
// screens of add-on apps (Insights, for one) import it and can't be built without it.
import type { SignupBannerProps } from "./types";

defineOptions({ inheritAttrs: false });
defineProps<SignupBannerProps>();
</script>
